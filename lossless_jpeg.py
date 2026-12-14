"""Pure-Python lossless JPEG metadata segment stripper (no pixel re-encoding)."""
from __future__ import annotations

import struct

_SOI = 0xD8
_EOI = 0xD9
_SOS = 0xDA
_COM = 0xFE

# Standalone markers without a 2-byte length field: TEM (0x01), RST0..RST7 (0xD0..0xD7), SOI, EOI.
_STANDALONE_MARKERS = frozenset({0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, _SOI, _EOI})


class LosslessJpegError(ValueError):
    """Raised when a JPEG byte stream cannot be safely stripped losslessly."""


def _find_scan_end(data: bytes, start: int) -> int:
    """Scan entropy-coded data after SOS until the next non-stuffed, non-RST marker."""
    n = len(data)
    i = start
    while i < n:
        ff = data.find(b"\xff", i)
        if ff == -1 or ff + 1 >= n:
            raise LosslessJpegError("JPEG tarama verisi beklenmedik şekilde sonlandı.")
        nxt = data[ff + 1]
        if nxt == 0x00:
            # Byte-stuffed 0xFF inside entropy stream.
            i = ff + 2
            continue
        if nxt == 0xFF:
            # Fill bytes before a marker.
            i = ff + 1
            continue
        if 0xD0 <= nxt <= 0xD7:
            # Restart markers (RST0..RST7) are part of scan data.
            i = ff + 2
            continue
        return ff
    raise LosslessJpegError("JPEG sonlandırma işaretçisi (EOI) bulunamadı.")


def strip_jpeg_segments(
    data: bytes,
    *,
    exif_payload: bytes | None = None,
) -> bytes:
    """Remove APP1-APP15 and COM segments from a JPEG stream without re-encoding DCT data.

    Retains SOI, clean JFIF APP0 (if present), Adobe APP14 (when needed for color transform),
    quantization/Huffman/SOF tables, entropy-coded SOS scan(s), and EOI.
    If ``exif_payload`` is provided (e.g. a minimal Copyright-only EXIF block starting with
    ``b'Exif\\x00\\x00'``), it is injected as a single clean APP1 segment immediately after SOI/APP0.
    """
    if len(data) < 4 or data[0] != 0xFF or data[1] != _SOI:
        raise LosslessJpegError("Geçerli bir JPEG başlığı (SOI) bulunamadı.")

    if exif_payload is not None:
        if not exif_payload.startswith(b"Exif\x00\x00"):
            exif_payload = b"Exif\x00\x00" + exif_payload
        if len(exif_payload) + 2 > 0xFFFF:
            raise LosslessJpegError("EXIF telif bloğu JPEG APP1 boyut sınırını aşıyor.")

    out = bytearray(b"\xff\xd8")
    exif_inserted = False
    pos = 2
    n = len(data)
    saw_sos = False
    saw_eoi = False

    def _maybe_insert_exif() -> None:
        nonlocal exif_inserted
        if exif_payload is not None and not exif_inserted:
            out.extend(b"\xff\xe1")
            out.extend(struct.pack(">H", len(exif_payload) + 2))
            out.extend(exif_payload)
            exif_inserted = True

    while pos < n:
        if data[pos] != 0xFF:
            raise LosslessJpegError(f"Beklenmeyen JPEG bayt dizisi (konum {pos}).")
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            raise LosslessJpegError("Eksik JPEG işaretçisi.")
        marker = data[pos]
        pos += 1

        if marker == _EOI:
            out.extend(b"\xff\xd9")
            saw_eoi = True
            break

        if marker in _STANDALONE_MARKERS:
            out.extend((0xFF, marker))
            continue

        if pos + 2 > n:
            raise LosslessJpegError("Kesilmiş JPEG segment uzunluğu.")
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > n:
            raise LosslessJpegError("Geçersiz JPEG segment uzunluğu.")

        payload = data[pos + 2 : pos + seg_len]
        raw_segment = bytes((0xFF, marker)) + data[pos : pos + seg_len]
        pos += seg_len

        if marker == _SOS:
            _maybe_insert_exif()
            saw_sos = True
            out.extend(raw_segment)
            scan_end = _find_scan_end(data, pos)
            out.extend(data[pos:scan_end])
            pos = scan_end
            continue

        # Strip COM and all metadata APP segments (APP1..APP15, except standard Adobe APP14).
        if marker == _COM:
            continue
        if marker == 0xE0:
            # Keep only standard JFIF APP0 header; strip JFXX thumbnail extensions.
            if payload.startswith(b"JFIF\x00"):
                out.extend(raw_segment)
                _maybe_insert_exif()
            continue
        if marker == 0xEE and payload.startswith(b"Adobe"):
            # Preserve Adobe color transform marker if present.
            out.extend(raw_segment)
            continue
        if 0xE1 <= marker <= 0xEF:
            # Strip APP1 (EXIF/XMP), APP2 (ICC/FPXR), APP13 (IPTC/Photoshop), and unknown APPn.
            continue

        # Keep essential image coding tables (DQT, DHT, DRI, SOF*, DNL, etc.).
        _maybe_insert_exif()
        out.extend(raw_segment)

    if not saw_sos or not saw_eoi:
        raise LosslessJpegError("JPEG akışı tam değil (SOS/EOI eksik).")

    return bytes(out)

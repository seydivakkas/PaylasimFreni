"""Bounded JPEG metadata inspection and fresh pixel-only JPEG export."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path
import sys
import warnings

from PIL import ExifTags, Image, ImageCms, ImageOps, UnidentifiedImageError

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_PIXELS = 30_000_000
DEFAULT_JPEG_QUALITY = 95

_TECHNICAL_INFO_KEYS = frozenset({
    "exif",
    "jfif",
    "jfif_version",
    "jfif_unit",
    "jfif_density",
    "dpi",
    "adobe",
    "adobe_transform",
    "progression",
})

# Windows Explorer EXIF tags stored as null-terminated UTF-16LE bytes.
_UTF16LE_EXIF_TAGS = frozenset({
    40091,  # XPTitle
    40092,  # XPComment
    40093,  # XPAuthor
    40094,  # XPKeywords
    40095,  # XPSubject
})


class MetadataError(ValueError):
    """Raised when a JPEG file cannot be inspected or safely cleaned."""


@dataclass(frozen=True)
class Field:
    """Single inspected metadata or technical field from a JPEG image."""

    name: str
    value: str
    review: bool


def format_bytes(size: int) -> str:
    """Format byte size in a concise human-readable form."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.2f} MiB"


def _load(path: str | Path) -> tuple[Image.Image, int]:
    with open(path, "rb") as f:
        data = f.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise MetadataError("JPEG 50 MiB sınırını aşıyor.")
    file_size = len(data)
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        im = Image.open(BytesIO(data), formats=["JPEG"])
        try:
            if im.width * im.height > MAX_PIXELS:
                raise MetadataError("Görüntü 30 megapiksel sınırını aşıyor.")
            im.load()
            return im, file_size
        except BaseException:
            im.close()
            raise


def _truncate(text: str, limit: int = 300) -> str:
    return text[:limit] + ("…" if len(text) > limit else "")


def _is_printable_text(text: str) -> bool:
    return bool(text) and all(ch.isprintable() or ch in "\r\n\t" for ch in text)


def _decode_user_comment(value: bytes) -> str | None:
    """Decode EXIF UserComment (tag 37510) with its 8-byte character code prefix."""
    if len(value) < 8:
        return None
    prefix, body = value[:8], value[8:]
    if prefix.startswith(b"ASCII"):
        decoded = body.decode("ascii", errors="ignore").strip("\x00").strip()
        return _truncate(decoded) if _is_printable_text(decoded) else None
    if prefix.startswith(b"UNICODE"):
        for enc in ("utf-16-le", "utf-16-be", "utf-8"):
            try:
                decoded = body.decode(enc).strip("\x00").strip()
                if _is_printable_text(decoded):
                    return _truncate(decoded)
            except UnicodeDecodeError:
                continue
    return None


def _short(value: object, decode_text: bool = False, tag_id: int | None = None) -> str:
    if isinstance(value, bytes):
        if tag_id in _UTF16LE_EXIF_TAGS:
            try:
                decoded = value.decode("utf-16-le").strip("\x00").strip()
                if _is_printable_text(decoded):
                    return _truncate(decoded)
            except UnicodeDecodeError:
                pass
        if tag_id == 37510:  # EXIF UserComment
            decoded_uc = _decode_user_comment(value)
            if decoded_uc is not None:
                return decoded_uc
        if decode_text:
            for enc in ("utf-8", "latin-1"):
                try:
                    decoded = value.decode(enc).strip("\x00").strip()
                    if _is_printable_text(decoded):
                        return _truncate(decoded)
                except UnicodeDecodeError:
                    continue
        return f"{len(value)} bayt (ikili veri)"
    text = str(value).strip("\x00")
    return _truncate(text)


def _decode_ref(ref: object) -> str:
    if isinstance(ref, bytes):
        return ref.decode("ascii", errors="ignore").strip("\x00").strip().upper()
    return str(ref).strip("\x00").strip().upper()


def _dms_to_decimal(dms: object, ref: object, max_abs: float) -> float | None:
    """Convert EXIF GPS degrees/minutes/seconds tuple to signed decimal degrees."""
    try:
        if not isinstance(dms, (tuple, list)) or len(dms) != 3:
            return None
        deg, minutes, seconds = (float(x) for x in dms)
        if not all(math.isfinite(v) for v in (deg, minutes, seconds)):
            return None
        dec = deg + (minutes / 60.0) + (seconds / 3600.0)
        if not math.isfinite(dec) or abs(dec) > max_abs:
            return None
        ref_str = _decode_ref(ref)
        if ref_str in ("S", "W"):
            dec = -abs(dec)
        elif ref_str in ("N", "E"):
            dec = abs(dec)
        return dec
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _format_gps_summary(gps_ifd: dict) -> str | None:
    lat = _dms_to_decimal(gps_ifd.get(2), gps_ifd.get(1), max_abs=90.0)
    lon = _dms_to_decimal(gps_ifd.get(4), gps_ifd.get(3), max_abs=180.0)
    if lat is None or lon is None:
        return None
    lat_dir = "N" if lat >= 0 else "S"
    lon_dir = "E" if lon >= 0 else "W"
    return f"{abs(lat):.6f}° {lat_dir}, {abs(lon):.6f}° {lon_dir}"


def _label_app_segment(marker: str, data: bytes) -> str:
    """Return a clear label for JPEG APP/COM markers."""
    if marker == "APP1":
        if data.startswith(b"Exif\x00\x00"):
            return "JPEG segment: APP1 (EXIF)"
        if data.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
            return "JPEG segment: APP1 (XMP)"
    elif marker == "APP2" and data.startswith(b"ICC_PROFILE\x00"):
        return "JPEG segment: APP2 (ICC Profili)"
    elif marker == "APP13" and data.startswith(b"Photoshop 3.0\x00"):
        return "JPEG segment: APP13 (IPTC/Photoshop)"
    elif marker == "COM":
        return "JPEG segment: COM (Yorum)"
    return f"JPEG segment: {marker}"


def inspect_jpeg(path: str | Path) -> list[Field]:
    """Inspect JPEG technical properties, EXIF/GPS tags, comments, and APP segments."""
    try:
        im, file_size = _load(path)
        with im:
            fields: list[Field] = [
                Field("Format", "JPEG", False),
                Field("Çözünürlük", f"{im.width} × {im.height}", False),
                Field("Renk modu", im.mode, False),
                Field("Dosya boyutu", format_bytes(file_size), False),
            ]

            exif = im.getexif()
            for tag_id, value in exif.items():
                if tag_id in (34665, 34853):
                    # Sub-IFD offset pointers are expanded into human-readable fields below.
                    continue
                fields.append(
                    Field(
                        f"EXIF: {ExifTags.TAGS.get(tag_id, str(tag_id))}",
                        _short(value, tag_id=tag_id),
                        True,
                    )
                )

            for ifd_id, label in ((34665, "EXIF ayrıntı"), (34853, "GPS")):
                if ifd_id in exif:
                    sub_ifd = exif.get_ifd(ifd_id)
                    if ifd_id == 34853:
                        coord_summary = _format_gps_summary(sub_ifd)
                        if coord_summary is not None:
                            fields.append(Field("GPS: Konum (Yaklaşık)", coord_summary, True))
                    tag_map = ExifTags.GPSTAGS if ifd_id == 34853 else ExifTags.TAGS
                    for tag_id, value in sub_ifd.items():
                        fields.append(
                            Field(
                                f"{label}: {tag_map.get(tag_id, str(tag_id))}",
                                _short(value, tag_id=tag_id),
                                True,
                            )
                        )

            for key, value in im.info.items():
                if key not in _TECHNICAL_INFO_KEYS:
                    is_comment = key.lower() == "comment"
                    fields.append(Field(key.upper(), _short(value, decode_text=is_comment), True))

            # Unknown APP/COM segments may carry metadata even if Pillow does not decode them.
            for marker, data in im.applist:
                if not (marker == "APP0" and data.startswith(b"JFIF\x00")) and not (
                    marker == "APP14" and data.startswith(b"Adobe")
                ):
                    fields.append(Field(_label_app_segment(marker, data), f"{len(data)} bayt", True))

            return fields
    except MetadataError:
        raise
    except (
        OSError,
        UnidentifiedImageError,
        ValueError,
        TypeError,
        KeyError,
        SyntaxError,
        OverflowError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise MetadataError(f"JPEG okunamadı: {exc}") from exc


def create_thumbnail(
    path: str | Path,
    max_size: tuple[int, int] = (160, 100),
) -> Image.Image:
    """Create a bounded, EXIF-oriented RGB thumbnail for GUI preview."""
    try:
        im, _ = _load(path)
        with im:
            oriented = ImageOps.exif_transpose(im)
            try:
                rgb = oriented.convert("RGB")
                rgb.thumbnail(max_size, Image.Resampling.LANCZOS)
                return rgb
            finally:
                if oriented is not im:
                    oriented.close()
    except MetadataError:
        raise
    except (
        OSError,
        UnidentifiedImageError,
        ValueError,
        TypeError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise MetadataError(f"Önizleme oluşturulamadı: {exc}") from exc


def clean_jpeg(
    source: str | Path,
    destination: str | Path,
    quality: int = DEFAULT_JPEG_QUALITY,
) -> Path:
    """Export a fresh pixel-only JPEG copy, applying EXIF orientation without overwriting."""
    source_path, dest_path = Path(source), Path(destination)
    if isinstance(quality, bool) or not isinstance(quality, int) or not (1 <= quality <= 100):
        raise MetadataError("JPEG kalitesi 1 ile 100 arasında tam sayı olmalıdır.")
    if dest_path.suffix.lower() not in (".jpg", ".jpeg"):
        raise MetadataError("Çıktı uzantısı .jpg veya .jpeg olmalıdır.")
    if not source_path.is_file():
        raise MetadataError("Kaynak JPEG dosyası bulunamadı.")
    if dest_path.exists() or source_path.resolve() == dest_path.resolve():
        raise MetadataError("Var olan dosyanın üzerine yazılmaz. Yeni bir ad seçin.")
    if not dest_path.parent.exists():
        raise MetadataError("Hedef klasör bulunamadı.")

    created = False
    try:
        im, _ = _load(source_path)
        with im:
            oriented = ImageOps.exif_transpose(im)
            try:
                if oriented.mode not in ("RGB", "L"):
                    raise MetadataError("Yalnızca RGB ve gri tonlu (L) JPEG dosyaları desteklenir.")
                icc = im.info.get("icc_profile")
                if icc:
                    try:
                        converted = ImageCms.profileToProfile(
                            oriented,
                            ImageCms.ImageCmsProfile(BytesIO(icc)),
                            ImageCms.createProfile("sRGB"),
                            outputMode="RGB",
                        )
                    except (OSError, ValueError, TypeError, ImageCms.PyCMSError) as exc:
                        raise MetadataError("Renk profili güvenli şekilde sRGB’ye dönüştürülemedi.") from exc
                    if converted is None:
                        raise MetadataError("Renk profili güvenli şekilde sRGB’ye dönüştürülemedi.")
                else:
                    converted = oriented.copy()

                try:
                    # Fresh pixel buffer avoids carrying source info/exif metadata.
                    with Image.new(converted.mode, converted.size) as fresh:
                        fresh.paste(converted)
                        buf = BytesIO()
                        save_kwargs: dict[str, object] = {"format": "JPEG", "quality": quality}
                        if converted.mode == "RGB":
                            save_kwargs["subsampling"] = 0
                        fresh.save(buf, **save_kwargs)

                    with Image.open(BytesIO(buf.getvalue()), formats=["JPEG"]) as check:
                        check.load()
                        has_extra_app = any(
                            not (m == "APP0" and d.startswith(b"JFIF\x00"))
                            for m, d in check.applist
                        )
                        extra_info = set(check.info) - _TECHNICAL_INFO_KEYS
                        if check.getexif() or has_extra_app or extra_info:
                            raise MetadataError("Çıktı metadata doğrulaması başarısız.")

                    with open(dest_path, "xb") as f:
                        created = True
                        f.write(buf.getbuffer())
                finally:
                    converted.close()
            finally:
                if oriented is not im:
                    oriented.close()
        return dest_path
    except (
        OSError,
        UnidentifiedImageError,
        ValueError,
        TypeError,
        KeyError,
        SyntaxError,
        OverflowError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        if created:
            try:
                dest_path.unlink()
            except OSError:
                pass
        if isinstance(exc, MetadataError):
            raise
        raise MetadataError(f"Temiz kopya oluşturulamadı: {exc}") from exc


def _ensure_utf8_stdio() -> None:
    """Ensure UTF-8 console output on Windows terminals when supported."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="metadata.py",
        description="PaylaşımFreni CLI — JPEG metadata inceleme ve temiz kopya oluşturma aracı.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="JPEG metadata alanlarını incele")
    p_inspect.add_argument("source", help="İncelenecek JPEG dosyasının yolu")
    p_inspect.add_argument("--only-risk", action="store_true", help="Yalnızca inceleme gereken alanları göster")
    p_inspect.add_argument("--json", action="store_true", dest="as_json", help="JSON biçiminde yazdır")

    p_clean = sub.add_parser("clean", help="Metadata içermeyen yeni JPEG kopyası kaydet")
    p_clean.add_argument("source", help="Kaynak JPEG dosyasının yolu")
    p_clean.add_argument("destination", help="Oluşturulacak yeni JPEG dosyasının yolu")
    p_clean.add_argument(
        "-q",
        "--quality",
        type=int,
        default=DEFAULT_JPEG_QUALITY,
        help="JPEG kaydetme kalitesi (1-100, varsayılan: 95)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run PaylaşımFreni in headless CLI mode.

    Exit codes:
      0: Clean inspect (0 review fields) or clean copy created successfully.
      1: Inspect found one or more review metadata fields.
      2: Error (invalid JPEG, overwrite blocked, or limit exceeded).
    """
    _ensure_utf8_stdio()
    parser = _build_cli_parser()
    args = parser.parse_args(argv)

    if args.command == "inspect":
        try:
            fields = inspect_jpeg(args.source)
        except MetadataError as exc:
            if args.as_json:
                print(json.dumps({"error": str(exc)}, ensure_ascii=False))
            else:
                print(f"Hata: {exc}", file=sys.stderr)
            return 2

        review_fields = [f for f in fields if f.review]
        visible = review_fields if args.only_risk else fields
        if args.as_json:
            payload = {
                "file": str(args.source),
                "total": len(fields),
                "review": len(review_fields),
                "technical": len(fields) - len(review_fields),
                "fields": [
                    {"name": f.name, "value": f.value, "review": f.review}
                    for f in visible
                ],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Dosya: {args.source}")
            print(
                f"Özet: {len(fields)} alan | {len(review_fields)} inceleme uyarısı | "
                f"{len(fields) - len(review_fields)} teknik bilgi"
            )
            for field in visible:
                tag = "İNCELE" if field.review else "TEKNİK"
                print(f"  [{tag}] {field.name}: {field.value}")
        return 1 if review_fields else 0

    try:
        src_size = Path(args.source).stat().st_size if Path(args.source).is_file() else 0
        out_path = clean_jpeg(args.source, args.destination, quality=args.quality)
        remaining = sum(f.review for f in inspect_jpeg(out_path))
        dst_size = out_path.stat().st_size
    except MetadataError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2

    print(
        f"Temiz kopya oluşturuldu: {out_path} "
        f"({format_bytes(src_size)} -> {format_bytes(dst_size)}, kalan inceleme uyarısı: {remaining})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

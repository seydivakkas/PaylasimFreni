"""Bounded multi-format image metadata inspection, cleaning, lossless JPEG strip, and batch CLI."""
from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path
import sys
import warnings

from PIL import ExifTags, Image, ImageCms, ImageOps, UnidentifiedImageError

from lossless_jpeg import LosslessJpegError, strip_jpeg_segments
from reporting import (
    BatchItemResult,
    BatchResult,
    CleanResult,
    export_comparison_report,
)

# Optional HEIC/HEIF/AVIF support via pillow-heif (if installed).
try:
    import pillow_heif as _pillow_heif

    _pillow_heif.register_heif_opener()
    HEIF_AVAILABLE = True
except Exception:
    HEIF_AVAILABLE = False

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_PIXELS = 30_000_000
DEFAULT_JPEG_QUALITY = 95

_COPYRIGHT_TAG = 33432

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
    "gamma",
    "chromaticity",
    "srgb",
    "aspect",
    "transparency",
    "interlace",
    "bits",
    "compression",
    "background",
    "loop",
    "duration",
    "timestamp",
})

# Windows Explorer EXIF tags stored as null-terminated UTF-16LE bytes.
_UTF16LE_EXIF_TAGS = frozenset({
    40091,  # XPTitle
    40092,  # XPComment
    40093,  # XPAuthor
    40094,  # XPKeywords
    40095,  # XPSubject
})

_EXT_TO_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".avif": "AVIF",
    ".heic": "HEIF",
    ".heif": "HEIF",
}


class MetadataError(ValueError):
    """Raised when an image file cannot be inspected or safely cleaned."""


@dataclass(frozen=True)
class Field:
    """Single inspected metadata or technical field from an image."""

    name: str
    value: str
    review: bool


def has_avif_support() -> bool:
    """Return True if Pillow (natively or via pillow-heif) supports AVIF."""
    return ".avif" in Image.registered_extensions()


def has_heif_support() -> bool:
    """Return True if optional pillow-heif support is installed."""
    return HEIF_AVAILABLE


def supported_formats() -> list[str]:
    """Return list of currently decodable Pillow format names."""
    formats = ["JPEG", "PNG", "WEBP"]
    if has_avif_support():
        formats.append("AVIF")
    if HEIF_AVAILABLE:
        formats.append("HEIF")
    return formats


def supported_extensions() -> tuple[str, ...]:
    """Return file extensions supported by the current environment."""
    exts = [".jpg", ".jpeg", ".png", ".webp"]
    if has_avif_support():
        exts.append(".avif")
    if HEIF_AVAILABLE:
        exts.extend([".heic", ".heif"])
    return tuple(exts)


def format_bytes(size: int) -> str:
    """Format byte size in a concise human-readable form."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.2f} MiB"


def _load(path: str | Path, *, allowed_formats: list[str] | None = None) -> tuple[Image.Image, bytes]:
    src = Path(path)
    suffix = src.suffix.lower()
    if suffix in (".heic", ".heif") and not HEIF_AVAILABLE:
        raise MetadataError(
            "HEIC/HEIF desteği için isteğe bağlı eklenti gerekli: 'pip install pillow-heif'."
        )
    if suffix == ".avif" and not has_avif_support():
        raise MetadataError(
            "AVIF desteği için Pillow>=11.3 veya 'pip install pillow-heif' gerekir."
        )

    with open(src, "rb") as f:
        data = f.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise MetadataError("Görüntü 50 MiB sınırını aşıyor.")

    fmts = allowed_formats if allowed_formats is not None else supported_formats()
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        im = Image.open(BytesIO(data), formats=fmts)
        try:
            if im.width * im.height > MAX_PIXELS:
                raise MetadataError("Görüntü 30 megapiksel sınırını aşıyor.")
            im.load()
            return im, data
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


def _extract_fields_from_image(im: Image.Image, file_size: int) -> list[Field]:
    fmt = (im.format or "UNKNOWN").upper()
    fields: list[Field] = [
        Field("Format", fmt, False),
        Field("Çözünürlük", f"{im.width} × {im.height}", False),
        Field("Renk modu", im.mode, False),
        Field("Dosya boyutu", format_bytes(file_size), False),
    ]

    exif = im.getexif()
    for tag_id, value in exif.items():
        if tag_id in (34665, 34853):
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

    # PNG text chunks (tEXt / iTXt / zTXt)
    png_text = getattr(im, "text", None)
    png_text_keys: set[str] = set()
    if isinstance(png_text, dict):
        for key, value in png_text.items():
            png_text_keys.add(key)
            if key == "XML:com.adobe.xmp":
                fields.append(Field("PNG XMP", _short(value, decode_text=True), True))
            else:
                fields.append(Field(f"PNG metin: {key}", _short(value, decode_text=True), True))

    for key, value in im.info.items():
        if key in _TECHNICAL_INFO_KEYS or key in png_text_keys:
            continue
        key_lower = key.lower()
        if key_lower == "icc_profile":
            fields.append(Field("ICC_PROFILE", _short(value), True))
        elif key_lower in ("xmp", "xml:com.adobe.xmp"):
            fields.append(Field("XMP", _short(value, decode_text=True), True))
        else:
            is_text = key_lower in ("comment", "description", "author", "software", "copyright")
            fields.append(Field(key.upper(), _short(value, decode_text=is_text), True))

    # JPEG APP / COM raw segments
    applist = getattr(im, "applist", None)
    if applist:
        for marker, data in applist:
            if not (marker == "APP0" and data.startswith(b"JFIF\x00")) and not (
                marker == "APP14" and data.startswith(b"Adobe")
            ):
                fields.append(Field(_label_app_segment(marker, data), f"{len(data)} bayt", True))

    return fields


def inspect_image(path: str | Path, *, allowed_formats: list[str] | None = None) -> list[Field]:
    """Inspect technical properties and hidden metadata across JPEG, PNG, WebP, AVIF, and HEIC."""
    try:
        im, data = _load(path, allowed_formats=allowed_formats)
        with im:
            return _extract_fields_from_image(im, len(data))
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
        raise MetadataError(f"Görüntü okunamadı: {exc}") from exc


def inspect_jpeg(path: str | Path) -> list[Field]:
    """Inspect a JPEG image strictly (backward-compatible wrapper)."""
    return inspect_image(path, allowed_formats=["JPEG"])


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


def _normalize_exif_copyright(text: str) -> str:
    """Normalize Copyright text for EXIF ASCII tag 33432 without ugly '?' loss."""
    cleaned = text.replace("©", "(c)").replace("®", "(R)").replace("™", "(TM)").strip()
    return cleaned.encode("ascii", errors="ignore").decode("ascii").strip() or "Copyright"


def _extract_copyright(im: Image.Image) -> str | None:
    """Extract existing Copyright string from EXIF tag 33432 or PNG text chunk."""
    exif = im.getexif()
    raw = exif.get(_COPYRIGHT_TAG)
    if raw is not None:
        text = _short(raw, decode_text=True).strip()
        if text:
            return _normalize_exif_copyright(text)
    png_text = getattr(im, "text", None)
    if isinstance(png_text, dict):
        for key in ("Copyright", "copyright"):
            val = png_text.get(key)
            if isinstance(val, str) and val.strip():
                return _normalize_exif_copyright(_truncate(val.strip()))
    return None


def _build_copyright_exif(copyright_text: str) -> bytes:
    fresh_exif = Image.Exif()
    fresh_exif[_COPYRIGHT_TAG] = copyright_text
    return fresh_exif.tobytes()


def _verify_clean_bytes(
    out_bytes: bytes,
    target_format: str,
    expected_copyright: str | None,
) -> list[Field]:
    """Verify in-memory that zero unintended metadata survived into the output bytes."""
    with Image.open(BytesIO(out_bytes), formats=[target_format]) as check:
        check.load()
        check_exif = check.getexif()

        if expected_copyright is not None:
            exif_keys = set(check_exif.keys())
            if exif_keys != {_COPYRIGHT_TAG}:
                raise MetadataError("Çıktı doğrulaması başarısız: Telif dışında EXIF alanı kaldı.")
            actual_cp = _short(check_exif.get(_COPYRIGHT_TAG), decode_text=True).strip()
            if actual_cp != expected_copyright:
                raise MetadataError("Çıktı doğrulaması başarısız: Telif alanı eşleşmedi.")
            for sub_id in (34665, 34853):
                if sub_id in check_exif:
                    raise MetadataError("Çıktı doğrulaması başarısız: Alt EXIF/GPS bloğu kaldı.")
        else:
            if check_exif:
                raise MetadataError("Çıktı metadata doğrulaması başarısız (EXIF kaldı).")

        # Verify JPEG APP segments
        applist = getattr(check, "applist", None)
        if applist:
            for marker, seg_data in applist:
                if marker == "APP0" and seg_data.startswith(b"JFIF\x00"):
                    continue
                if marker == "APP14" and seg_data.startswith(b"Adobe"):
                    continue
                if expected_copyright is not None and marker == "APP1" and seg_data.startswith(b"Exif\x00\x00"):
                    continue
                raise MetadataError(f"Çıktı metadata doğrulaması başarısız ({marker} segmenti kaldı).")

        # Verify PNG text chunks
        png_text = getattr(check, "text", None)
        if isinstance(png_text, dict) and png_text:
            raise MetadataError("Çıktı metadata doğrulaması başarısız (PNG metin bloğu kaldı).")

        # Verify non-technical info keys
        extra_info = set(check.info) - _TECHNICAL_INFO_KEYS
        if extra_info:
            raise MetadataError(f"Çıktı metadata doğrulaması başarısız ({', '.join(sorted(extra_info))}).")

        return _extract_fields_from_image(check, len(out_bytes))


def _prepare_target_mode(im: Image.Image, target_format: str) -> Image.Image:
    """Ensure the image mode is safely compatible with the target encoder."""
    mode = im.mode
    if target_format == "JPEG":
        if mode in ("RGB", "L"):
            return im.copy()
        if mode in ("RGBA", "LA", "P"):
            raise MetadataError(
                "Şeffaflık/palet içeren görüntüyü JPEG olarak kaydetmek yerine PNG veya WebP seçin."
            )
        raise MetadataError("JPEG yalnızca RGB ve gri tonlu (L) modları destekler.")

    # PNG / WEBP / AVIF / HEIF
    if mode in ("RGB", "RGBA", "L", "LA"):
        if target_format in ("AVIF", "HEIF") and mode in ("L", "LA"):
            return im.convert("RGBA" if mode == "LA" else "RGB")
        return im.copy()
    if mode == "P":
        has_alpha = "transparency" in im.info
        return im.convert("RGBA" if has_alpha else "RGB")
    if mode == "CMYK":
        raise MetadataError("CMYK renk modu desteklenmiyor.")
    return im.convert("RGB")


def clean_image(
    source: str | Path,
    destination: str | Path,
    *,
    quality: int = DEFAULT_JPEG_QUALITY,
    lossless: bool = False,
    keep_copyright: bool = False,
    allowed_source_formats: list[str] | None = None,
) -> CleanResult:
    """Export a clean copy of JPEG/PNG/WebP/AVIF/HEIC without overwriting the original."""
    source_path, dest_path = Path(source), Path(destination)
    if isinstance(quality, bool) or not isinstance(quality, int) or not (1 <= quality <= 100):
        raise MetadataError("Kalite değeri 1 ile 100 arasında tam sayı olmalıdır.")

    dest_suffix = dest_path.suffix.lower()
    target_format = _EXT_TO_FORMAT.get(dest_suffix)
    if target_format is None:
        raise MetadataError(
            "Desteklenmeyen çıktı uzantısı. (.jpg, .jpeg, .png, .webp, .avif, .heic/.heif kullanın)"
        )
    if target_format == "HEIF" and not HEIF_AVAILABLE:
        raise MetadataError("HEIC/HEIF kaydı için 'pip install pillow-heif' gerekir.")
    if target_format == "AVIF" and not has_avif_support():
        raise MetadataError("AVIF kaydı için Pillow>=11.3 veya 'pip install pillow-heif' gerekir.")

    if not source_path.is_file():
        raise MetadataError("Kaynak görüntü dosyası bulunamadı.")
    if dest_path.exists() or source_path.resolve() == dest_path.resolve():
        raise MetadataError("Var olan dosyanın üzerine yazılmaz. Yeni bir ad seçin.")
    if not dest_path.parent.exists():
        raise MetadataError("Hedef klasör bulunamadı.")

    created = False
    try:
        im, raw_bytes = _load(source_path, allowed_formats=allowed_source_formats)
        with im:
            src_format = (im.format or "").upper()
            before_fields = tuple(_extract_fields_from_image(im, len(raw_bytes)))
            copyright_text = _extract_copyright(im) if keep_copyright else None
            exif_bytes = _build_copyright_exif(copyright_text) if copyright_text else None

            if getattr(im, "is_animated", False):
                raise MetadataError("Hareketli (animasyonlu) görüntüler temizleme modunda desteklenmez.")

            # Optional lossless JPEG segment stripping (no pixel re-encoding).
            if lossless:
                if src_format != "JPEG" or target_format != "JPEG":
                    raise MetadataError("Kayıpsız segment temizleme yalnızca JPEG → JPEG için desteklenir.")
                orientation = im.getexif().get(274)
                if orientation not in (None, 1):
                    raise MetadataError(
                        f"Bu JPEG EXIF yön bilgisi içeriyor (Orientation={orientation}). "
                        "Kayıpsız modda fotoğraf yan yatmaması için yeniden kodlama modunu kullanın."
                    )
                if im.mode not in ("RGB", "L"):
                    raise MetadataError("Kayıpsız JPEG temizleme yalnızca RGB ve gri tonlu (L) destekler.")
                try:
                    out_bytes = strip_jpeg_segments(raw_bytes, exif_payload=exif_bytes)
                except LosslessJpegError as exc:
                    raise MetadataError(f"Kayıpsız temizleme başarısız: {exc}") from exc

                after_fields = tuple(_verify_clean_bytes(out_bytes, "JPEG", copyright_text))
                with open(dest_path, "xb") as f:
                    created = True
                    f.write(out_bytes)
                return CleanResult(
                    source=source_path,
                    destination=dest_path,
                    image_format="JPEG",
                    before_bytes=len(raw_bytes),
                    after_bytes=len(out_bytes),
                    quality=quality,
                    lossless=True,
                    keep_copyright=bool(copyright_text),
                    before_fields=before_fields,
                    after_fields=after_fields,
                )

            # Standard safe pixel re-encode pipeline.
            oriented = ImageOps.exif_transpose(im)
            try:
                if oriented.mode == "CMYK":
                    raise MetadataError("CMYK renk modu desteklenmiyor.")

                icc = im.info.get("icc_profile")
                if icc:
                    try:
                        # Convert ICC profile safely to sRGB while preserving alpha if present.
                        alpha_band = oriented.getchannel("A") if oriented.mode in ("RGBA", "LA") else None
                        rgb_source = oriented.convert("RGB") if oriented.mode in ("RGBA", "LA", "P") else oriented
                        converted_rgb = ImageCms.profileToProfile(
                            rgb_source,
                            ImageCms.ImageCmsProfile(BytesIO(icc)),
                            ImageCms.createProfile("sRGB"),
                            outputMode="RGB",
                        )
                        if rgb_source is not oriented:
                            rgb_source.close()
                    except (OSError, ValueError, TypeError, ImageCms.PyCMSError) as exc:
                        raise MetadataError("Renk profili güvenli şekilde sRGB’ye dönüştürülemedi.") from exc
                    if converted_rgb is None:
                        raise MetadataError("Renk profili güvenli şekilde sRGB’ye dönüştürülemedi.")
                    if alpha_band is not None:
                        converted_rgb.putalpha(alpha_band)
                    converted = _prepare_target_mode(converted_rgb, target_format)
                    converted_rgb.close()
                else:
                    converted = _prepare_target_mode(oriented, target_format)

                try:
                    # Fresh pixel buffer ensures zero inherited info/exif metadata.
                    with Image.new(converted.mode, converted.size) as fresh:
                        fresh.paste(converted)
                        buf = BytesIO()
                        save_kwargs: dict[str, object] = {"format": target_format}
                        if target_format == "JPEG":
                            save_kwargs["quality"] = quality
                            if converted.mode == "RGB":
                                save_kwargs["subsampling"] = 0
                        elif target_format in ("WEBP", "AVIF", "HEIF"):
                            save_kwargs["quality"] = quality
                        elif target_format == "PNG":
                            save_kwargs["optimize"] = True
                        if exif_bytes is not None:
                            save_kwargs["exif"] = exif_bytes
                        fresh.save(buf, **save_kwargs)

                    out_bytes = buf.getvalue()
                    after_fields = tuple(_verify_clean_bytes(out_bytes, target_format, copyright_text))

                    with open(dest_path, "xb") as f:
                        created = True
                        f.write(out_bytes)
                finally:
                    converted.close()
            finally:
                if oriented is not im:
                    oriented.close()

        return CleanResult(
            source=source_path,
            destination=dest_path,
            image_format=target_format,
            before_bytes=len(raw_bytes),
            after_bytes=len(out_bytes),
            quality=quality,
            lossless=False,
            keep_copyright=bool(copyright_text),
            before_fields=before_fields,
            after_fields=after_fields,
        )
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


def clean_jpeg(
    source: str | Path,
    destination: str | Path,
    quality: int = DEFAULT_JPEG_QUALITY,
    *,
    lossless: bool = False,
    keep_copyright: bool = False,
) -> Path:
    """Backward-compatible strict JPEG cleaner returning the output Path."""
    dest = Path(destination)
    if dest.suffix.lower() not in (".jpg", ".jpeg"):
        raise MetadataError("Çıktı uzantısı .jpg veya .jpeg olmalıdır.")
    result = clean_image(
        source,
        dest,
        quality=quality,
        lossless=lossless,
        keep_copyright=keep_copyright,
        allowed_source_formats=["JPEG"],
    )
    return result.destination


def clean_batch(
    source_dir: str | Path,
    dest_dir: str | Path,
    *,
    recursive: bool = False,
    quality: int = DEFAULT_JPEG_QUALITY,
    lossless: bool = False,
    keep_copyright: bool = False,
    progress_callback: Callable[[int, int, BatchItemResult], None] | None = None,
) -> BatchResult:
    """Clean all supported images from source_dir into a separate dest_dir without overwriting."""
    src_root = Path(source_dir).resolve()
    dst_root = Path(dest_dir).resolve()

    if not src_root.is_dir():
        raise MetadataError("Kaynak klasör bulunamadı.")
    if src_root == dst_root:
        raise MetadataError("Hedef klasör kaynak klasörle aynı olamaz. Farklı bir klasör seçin.")
    if recursive and dst_root.is_relative_to(src_root):
        raise MetadataError("Alt klasörler açıkken hedef klasör kaynak klasörün içinde olamaz.")

    dst_root.mkdir(parents=True, exist_ok=True)
    exts = set(supported_extensions())
    iterator = src_root.rglob("*") if recursive else src_root.glob("*")
    files = sorted(p for p in iterator if p.is_file() and p.suffix.lower() in exts)

    items: list[BatchItemResult] = []
    total = len(files)
    for idx, src_file in enumerate(files, start=1):
        rel = src_file.relative_to(src_root)
        target_file = dst_root / rel
        target_file.parent.mkdir(parents=True, exist_ok=True)
        use_lossless = lossless and src_file.suffix.lower() in (".jpg", ".jpeg")
        try:
            res = clean_image(
                src_file,
                target_file,
                quality=quality,
                lossless=use_lossless,
                keep_copyright=keep_copyright,
            )
            item = BatchItemResult(source=src_file, destination=res.destination, ok=True, result=res)
        except MetadataError as exc:
            item = BatchItemResult(source=src_file, destination=None, ok=False, error=str(exc))
        items.append(item)
        if progress_callback is not None:
            progress_callback(idx, total, item)

    return BatchResult(
        source_dir=src_root,
        dest_dir=dst_root,
        recursive=recursive,
        quality=quality,
        lossless=lossless,
        keep_copyright=keep_copyright,
        items=tuple(items),
    )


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
        description="PaylaşımFreni CLI — JPEG/PNG/WebP/AVIF/HEIC metadata inceleme ve temizleme aracı.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Görüntü metadata alanlarını incele")
    p_inspect.add_argument("source", help="İncelenecek görüntü dosyasının yolu")
    p_inspect.add_argument("--only-risk", action="store_true", help="Yalnızca inceleme gereken alanları göster")
    p_inspect.add_argument("--json", action="store_true", dest="as_json", help="JSON biçiminde yazdır")

    p_clean = sub.add_parser("clean", help="Metadata içermeyen yeni görüntü kopyası kaydet")
    p_clean.add_argument("source", help="Kaynak görüntü dosyasının yolu")
    p_clean.add_argument("destination", help="Oluşturulacak yeni görüntü dosyasının yolu")
    p_clean.add_argument(
        "-q",
        "--quality",
        type=int,
        default=DEFAULT_JPEG_QUALITY,
        help="Kaydetme kalitesi (1-100, varsayılan: 95)",
    )
    p_clean.add_argument("--lossless", action="store_true", help="Kayıpsız JPEG segment temizleme (yeniden kodlama yok)")
    p_clean.add_argument("--keep-copyright", action="store_true", help="Yalnızca telif (Copyright) alanını koru")
    p_clean.add_argument("--report", help="Öncesi/Sonrası rapor çıktı yolu (.md veya .html)")
    p_clean.add_argument("--lang", choices=("tr", "en"), default="tr", help="Rapor dili (tr veya en)")

    p_batch = sub.add_parser("batch", help="Bir klasördeki tüm desteklenen görüntüleri hedef klasöre temizle")
    p_batch.add_argument("source_dir", help="Kaynak klasör yolu")
    p_batch.add_argument("dest_dir", help="Yeni çıktı klasörü yolu")
    p_batch.add_argument("-r", "--recursive", action="store_true", help="Alt klasörleri de işle")
    p_batch.add_argument(
        "-q",
        "--quality",
        type=int,
        default=DEFAULT_JPEG_QUALITY,
        help="Kaydetme kalitesi (1-100, varsayılan: 95)",
    )
    p_batch.add_argument("--lossless", action="store_true", help="JPEG dosyalarında kayıpsız segment temizleme kullan")
    p_batch.add_argument("--keep-copyright", action="store_true", help="Yalnızca telif (Copyright) alanını koru")
    p_batch.add_argument("--report", help="Öncesi/Sonrası toplu rapor çıktı yolu (.md veya .html)")
    p_batch.add_argument("--lang", choices=("tr", "en"), default="tr", help="Rapor dili (tr veya en)")
    p_batch.add_argument("--json", action="store_true", dest="as_json", help="JSON biçiminde özet yazdır")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run PaylaşımFreni in headless CLI mode.

    Exit codes:
      0: Clean inspect (0 review fields) or clean/batch completed without errors.
      1: Inspect found review metadata fields, or batch finished with partial file errors.
      2: Error (invalid file, overwrite blocked, limit exceeded, or invalid arguments).
    """
    _ensure_utf8_stdio()
    parser = _build_cli_parser()
    args = parser.parse_args(argv)

    if args.command == "inspect":
        try:
            fields = inspect_image(args.source)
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

    if args.command == "clean":
        try:
            res = clean_image(
                args.source,
                args.destination,
                quality=args.quality,
                lossless=args.lossless,
                keep_copyright=args.keep_copyright,
            )
            if args.report:
                export_comparison_report(res, args.report, lang=args.lang)
        except (MetadataError, ValueError, OSError) as exc:
            print(f"Hata: {exc}", file=sys.stderr)
            return 2

        mode_txt = "kayıpsız" if res.lossless else f"kalite={res.quality}"
        print(
            f"Temiz kopya oluşturuldu: {res.destination} "
            f"({format_bytes(res.before_bytes)} -> {format_bytes(res.after_bytes)}, "
            f"{mode_txt}, kalan inceleme uyarısı: {res.after_review_count})"
        )
        return 0

    # batch command
    try:
        batch_res = clean_batch(
            args.source_dir,
            args.dest_dir,
            recursive=args.recursive,
            quality=args.quality,
            lossless=args.lossless,
            keep_copyright=args.keep_copyright,
        )
        if args.report:
            export_comparison_report(batch_res, args.report, lang=args.lang)
    except (MetadataError, ValueError, OSError) as exc:
        if getattr(args, "as_json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"Hata: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        payload = {
            "source_dir": str(batch_res.source_dir),
            "dest_dir": str(batch_res.dest_dir),
            "total": len(batch_res.items),
            "cleaned": batch_res.cleaned_count,
            "failed": batch_res.failed_count,
            "before_bytes": batch_res.total_before_bytes,
            "after_bytes": batch_res.total_after_bytes,
            "removed_fields": batch_res.total_removed_fields,
            "items": [
                {
                    "source": str(it.source),
                    "destination": str(it.destination) if it.destination else None,
                    "ok": it.ok,
                    "error": it.error,
                    "remaining_warnings": it.result.after_review_count if it.result else None,
                }
                for it in batch_res.items
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"Toplu temizleme tamamlandı: {batch_res.cleaned_count}/{len(batch_res.items)} temizlendi, "
            f"{batch_res.failed_count} hata "
            f"({format_bytes(batch_res.total_before_bytes)} -> {format_bytes(batch_res.total_after_bytes)})"
        )
        for it in batch_res.items:
            if not it.ok:
                print(f"  [HATA] {it.source.name}: {it.error}", file=sys.stderr)
    return 1 if batch_res.failed_count else 0


if __name__ == "__main__":
    raise SystemExit(main())

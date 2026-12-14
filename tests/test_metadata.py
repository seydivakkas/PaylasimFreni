import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageCms, PngImagePlugin

from i18n import t
from main import (
    _create_app_class,
    build_report_text,
    build_summary_text,
    filter_and_sort_fields,
    format_column_heading,
    truncate_filename,
)
from metadata import (
    Field,
    MetadataError,
    _dms_to_decimal,
    clean_batch,
    clean_image,
    clean_jpeg,
    create_thumbnail,
    format_bytes,
    has_avif_support,
    inspect_image,
    inspect_jpeg,
)
from reporting import export_comparison_report


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.src = self.base / "in.jpg"
        self.dst = self.base / "out.jpg"
        with Image.new("RGB", (20, 40), "red") as im:
            e = Image.Exif()
            e[315] = "Synthetic author"
            e[33432] = "(c) 2026 Demo Studio"
            e[274] = 6
            e[34853] = {
                1: "N",
                2: (41.0, 0.0, 9.72),
                3: "E",
                4: (39.0, 43.0, 0.48),
            }
            im.save(self.src, exif=e, comment=b"synthetic comment")

    def test_inspect_decodes_gps_comment_and_segment_labels(self):
        fields = inspect_jpeg(self.src)
        self.assertTrue(any(f.name == "Dosya boyutu" and not f.review for f in fields))
        self.assertTrue(any("Artist" in f.name and f.review for f in fields))
        self.assertTrue(any(f.name == "GPS: Konum (Yaklaşık)" and "41.002700° N" in f.value for f in fields))
        self.assertTrue(any(f.name == "COMMENT" and "synthetic comment" in f.value for f in fields))
        self.assertTrue(any(f.name == "JPEG segment: APP1 (EXIF)" and f.review for f in fields))
        self.assertTrue(any(f.name == "JPEG segment: COM (Yorum)" and f.review for f in fields))

    def test_inspect_decodes_windows_xp_utf16_and_user_comment(self):
        xp_src = self.base / "xp_in.jpg"
        with Image.new("RGB", (32, 32), "green") as im:
            e = Image.Exif()
            e[40093] = "Seydi Eryılmaz".encode("utf-16-le") + b"\x00\x00"  # XPAuthor
            e[34665] = {37510: b"ASCII\x00\x00\x00Hidden user note"}  # UserComment
            im.save(xp_src, exif=e)
        fields = inspect_jpeg(xp_src)
        self.assertTrue(any("XPAuthor" in f.name and "Seydi Eryılmaz" in f.value for f in fields))
        self.assertTrue(any("UserComment" in f.name and "Hidden user note" in f.value for f in fields))

    def test_gps_bytes_ref_and_invalid_values(self):
        self.assertAlmostEqual(_dms_to_decimal((33.0, 51.0, 54.0), b"S\x00", 90.0), -33.865, places=3)
        self.assertAlmostEqual(_dms_to_decimal((151.0, 12.0, 36.0), b"W", 180.0), -151.21, places=3)
        self.assertIsNone(_dms_to_decimal((float("nan"), 0.0, 0.0), "N", 90.0))
        self.assertIsNone(_dms_to_decimal((float("inf"), 0.0, 0.0), "N", 90.0))
        self.assertIsNone(_dms_to_decimal((95.0, 0.0, 0.0), "N", 90.0))
        self.assertIsNone(_dms_to_decimal((200.0, 0.0, 0.0), "E", 180.0))
        self.assertIsNone(_dms_to_decimal("bad", "N", 90.0))

    def test_clean_orientation_and_original(self):
        digest = hashlib.sha256(self.src.read_bytes()).digest()
        clean_jpeg(self.src, self.dst)
        self.assertFalse(any(f.review for f in inspect_jpeg(self.dst)))
        with Image.open(self.dst) as im:
            self.assertEqual(im.size, (40, 20))
            self.assertFalse(im.getexif())
            self.assertNotIn("comment", im.info)
        self.assertEqual(hashlib.sha256(self.src.read_bytes()).digest(), digest)

    def test_clean_grayscale_with_orientation(self):
        gray_src = self.base / "gray_in.jpg"
        gray_dst = self.base / "gray_out.jpg"
        with Image.new("L", (16, 32), 128) as im:
            e = Image.Exif()
            e[274] = 6
            e[315] = "Gray Author"
            im.save(gray_src, exif=e)
        clean_jpeg(gray_src, gray_dst, quality=90)
        self.assertFalse(any(f.review for f in inspect_jpeg(gray_dst)))
        with Image.open(gray_dst) as im:
            self.assertEqual(im.mode, "L")
            self.assertEqual(im.size, (32, 16))

    def test_clean_icc_profile_to_srgb_and_corrupt_icc_rejected(self):
        icc_src = self.base / "icc_in.jpg"
        icc_dst = self.base / "icc_out.jpg"
        srgb_bytes = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        with Image.new("RGB", (30, 30), "blue") as im:
            im.save(icc_src, format="JPEG", icc_profile=srgb_bytes)
        fields = inspect_jpeg(icc_src)
        self.assertTrue(any(f.name == "JPEG segment: APP2 (ICC Profili)" and f.review for f in fields))
        clean_jpeg(icc_src, icc_dst, quality=90)
        self.assertFalse(any(f.review for f in inspect_jpeg(icc_dst)))

        bad_icc_src = self.base / "bad_icc.jpg"
        bad_icc_dst = self.base / "bad_icc_out.jpg"
        with Image.new("RGB", (20, 20), "purple") as im:
            im.save(bad_icc_src, format="JPEG", icc_profile=b"NOT_A_VALID_ICC_PROFILE")
        self.assertRaises(MetadataError, clean_jpeg, bad_icc_src, bad_icc_dst)
        self.assertFalse(bad_icc_dst.exists())

    def test_lossless_jpeg_pixel_identical_and_orientation_guard(self):
        # Rotated JPEG (Orientation=6) must be rejected in lossless mode to avoid sideways output.
        self.assertRaises(MetadataError, clean_image, self.src, self.dst, lossless=True)

        upright_src = self.base / "upright.jpg"
        upright_dst = self.base / "upright_lossless.jpg"
        with Image.new("RGB", (64, 48), (18, 120, 200)) as im:
            e = Image.Exif()
            e[274] = 1
            e[315] = "Private Photographer"
            e[33432] = "(c) 2026 Kept Rights"
            e[34853] = {1: "N", 2: (40.0, 0.0, 0.0), 3: "E", 4: (29.0, 0.0, 0.0)}
            im.save(upright_src, format="JPEG", exif=e, comment=b"secret com", quality=92)

        res = clean_image(upright_src, upright_dst, lossless=True)
        self.assertTrue(res.lossless)
        self.assertEqual(res.after_review_count, 0)
        self.assertLess(res.after_bytes, res.before_bytes)

        # Decoded pixels must be 100% identical (no DCT re-encoding).
        with Image.open(upright_src) as im1, Image.open(upright_dst) as im2:
            self.assertIsNone(ImageChops.difference(im1, im2).getbbox())

        # Lossless + keep_copyright keeps ONLY Copyright tag 33432 and strips everything else.
        upright_cp_dst = self.base / "upright_lossless_cp.jpg"
        res_cp = clean_image(upright_src, upright_cp_dst, lossless=True, keep_copyright=True)
        self.assertTrue(res_cp.keep_copyright)
        with Image.open(upright_cp_dst) as im_cp:
            ex = im_cp.getexif()
            self.assertEqual(set(ex.keys()), {33432})
            self.assertEqual(ex[33432], "(c) 2026 Kept Rights")
            self.assertNotIn("comment", im_cp.info)

    def test_selective_copyright_reencode(self):
        cp_dst = self.base / "out_cp.jpg"
        res = clean_image(self.src, cp_dst, quality=92, keep_copyright=True)
        self.assertTrue(res.keep_copyright)
        with Image.open(cp_dst) as im:
            ex = im.getexif()
            self.assertEqual(set(ex.keys()), {33432})
            self.assertEqual(ex[33432], "(c) 2026 Demo Studio")
            self.assertEqual(im.size, (40, 20))  # Orientation still transposed!

    def test_png_text_chunks_and_alpha_cleaning(self):
        png_src = self.base / "sample.png"
        png_dst = self.base / "sample_clean.png"
        png_cp_dst = self.base / "sample_cp.png"

        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Hidden PNG Author")
        info.add_itxt("Description", "Türkçe iTXt gizli açıklama")
        info.add_text("Comment", "Compressed zTXt note", zip=True)
        info.add_text("Copyright", "© 2026 PNG Owner")
        with Image.new("RGBA", (32, 24), (10, 200, 150, 128)) as im:
            im.save(png_src, format="PNG", pnginfo=info)

        fields = inspect_image(png_src)
        self.assertTrue(any(f.name == "Format" and f.value == "PNG" for f in fields))
        self.assertTrue(any("PNG metin: Author" in f.name and f.review for f in fields))
        self.assertTrue(any("PNG metin: Description" in f.name and "Türkçe iTXt" in f.value for f in fields))

        res = clean_image(png_src, png_dst)
        self.assertEqual(res.image_format, "PNG")
        self.assertEqual(res.after_review_count, 0)
        with Image.open(png_dst) as cleaned:
            self.assertEqual(cleaned.mode, "RGBA")
            self.assertEqual(cleaned.getpixel((0, 0))[3], 128)
            self.assertEqual(cleaned.text, {})

        res_cp = clean_image(png_src, png_cp_dst, keep_copyright=True)
        self.assertTrue(res_cp.keep_copyright)
        with Image.open(png_cp_dst) as cleaned_cp:
            self.assertEqual(set(cleaned_cp.getexif().keys()), {33432})
            self.assertEqual(cleaned_cp.getexif()[33432], "(c) 2026 PNG Owner")
            self.assertEqual(cleaned_cp.text, {})

    def test_webp_and_animated_webp_handling(self):
        webp_src = self.base / "photo.webp"
        webp_dst = self.base / "photo_clean.webp"
        with Image.new("RGBA", (40, 30), (20, 40, 220, 200)) as im:
            e = Image.Exif()
            e[315] = "WebP Author"
            im.save(webp_src, format="WEBP", exif=e.tobytes(), xmp=b"<xmp>secret</xmp>")

        fields = inspect_image(webp_src)
        self.assertTrue(any(f.name == "Format" and f.value == "WEBP" for f in fields))
        self.assertTrue(any("Artist" in f.name and f.review for f in fields))
        self.assertTrue(any(f.name == "XMP" and f.review for f in fields))

        res = clean_image(webp_src, webp_dst, quality=90)
        self.assertEqual(res.after_review_count, 0)
        with Image.open(webp_dst) as cleaned:
            self.assertEqual(cleaned.mode, "RGBA")

        # Animated WebP must be rejected cleanly so frames are not silently discarded.
        anim_src = self.base / "anim.webp"
        f1 = Image.new("RGB", (16, 16), "red")
        f2 = Image.new("RGB", (16, 16), "blue")
        f1.save(anim_src, format="WEBP", save_all=True, append_images=[f2], duration=100)
        f1.close()
        f2.close()
        self.assertRaises(MetadataError, clean_image, anim_src, self.base / "anim_out.webp")

    def test_avif_and_optional_heic_error(self):
        if has_avif_support():
            avif_src = self.base / "mobile.avif"
            avif_dst = self.base / "mobile_clean.avif"
            with Image.new("RGB", (32, 32), "orange") as im:
                e = Image.Exif()
                e[315] = "AVIF Photographer"
                im.save(avif_src, format="AVIF", exif=e.tobytes())
            fields = inspect_image(avif_src)
            self.assertTrue(any(f.name == "Format" and f.value == "AVIF" for f in fields))
            self.assertTrue(any("Artist" in f.name and f.review for f in fields))
            res = clean_image(avif_src, avif_dst, quality=85)
            self.assertEqual(res.after_review_count, 0)

        # Missing optional pillow-heif must show an actionable installation message.
        fake_heic = self.base / "phone.heic"
        fake_heic.write_bytes(b"fake")
        with patch("metadata.HEIF_AVAILABLE", False):
            with self.assertRaises(MetadataError) as ctx:
                inspect_image(fake_heic)
            self.assertIn("pillow-heif", str(ctx.exception))

    def test_batch_clean_and_reports(self):
        src_dir = self.base / "batch_in"
        sub_dir = src_dir / "nested"
        dst_dir = self.base / "batch_out"
        sub_dir.mkdir(parents=True)

        # Create JPEG + PNG + nested WebP
        with Image.new("RGB", (24, 24), "navy") as im:
            e = Image.Exif()
            e[315] = "Batch Artist"
            im.save(src_dir / "a.jpg", format="JPEG", exif=e)
        info = PngImagePlugin.PngInfo()
        info.add_text("Author", "Batch PNG")
        with Image.new("RGB", (24, 24), "teal") as im:
            im.save(src_dir / "b.png", format="PNG", pnginfo=info)
        with Image.new("RGB", (24, 24), "gold") as im:
            e = Image.Exif()
            e[315] = "Nested WebP"
            im.save(sub_dir / "c.webp", format="WEBP", exif=e.tobytes())

        # Same dir or nested output dir must be rejected.
        self.assertRaises(MetadataError, clean_batch, src_dir, src_dir)
        self.assertRaises(MetadataError, clean_batch, src_dir, src_dir / "out", recursive=True)

        batch_res = clean_batch(src_dir, dst_dir, recursive=True, quality=90)
        self.assertEqual(batch_res.cleaned_count, 3)
        self.assertEqual(batch_res.failed_count, 0)
        self.assertTrue((dst_dir / "a.jpg").is_file())
        self.assertTrue((dst_dir / "b.png").is_file())
        self.assertTrue((dst_dir / "nested" / "c.webp").is_file())

        # Export Before/After comparison reports in MD & HTML (TR + EN)
        md_path = export_comparison_report(batch_res, self.base / "batch.md", lang="tr")
        html_path = export_comparison_report(batch_res, self.base / "batch.html", lang="en")
        self.assertIn("Toplu Temizleme", md_path.read_text(encoding="utf-8"))
        self.assertIn("Batch Cleaning Comparison Report", html_path.read_text(encoding="utf-8"))

        single_res = batch_res.items[0].result
        self.assertIsNotNone(single_res)
        s_md = export_comparison_report(single_res, self.base / "single.md", lang="en")
        s_html = export_comparison_report(single_res, self.base / "single.html", lang="tr")
        self.assertIn("Before / After Comparison Report", s_md.read_text(encoding="utf-8"))
        self.assertIn("Kaldırılan Üst Veri Alanları", s_html.read_text(encoding="utf-8"))

    def test_create_thumbnail_applies_orientation(self):
        with create_thumbnail(self.src, max_size=(30, 30)) as thumb:
            self.assertEqual(thumb.mode, "RGB")
            self.assertEqual(thumb.size, (30, 15))

    def test_no_overwrite(self):
        self.dst.write_bytes(b"existing")
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst)
        self.assertEqual(self.dst.read_bytes(), b"existing")
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.src)

    def test_invalid_inputs_and_quality(self):
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst, quality=0)
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst, quality=101)
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst, quality=True)
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst, quality=False)
        self.assertRaises(MetadataError, clean_jpeg, self.base / "missing.jpg", self.dst)

        self.src.write_bytes(b"not JPEG")
        self.assertRaises(MetadataError, inspect_jpeg, self.src)
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst)
        self.assertFalse(self.dst.exists())

    def test_file_limit(self):
        with patch("metadata.MAX_FILE_BYTES", 10):
            self.assertRaises(MetadataError, inspect_jpeg, self.src)

    def test_pixel_limit(self):
        with patch("metadata.MAX_PIXELS", 10):
            self.assertRaises(MetadataError, inspect_jpeg, self.src)

    def test_format_and_extension(self):
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.base / "out.png")
        with Image.new("RGB", (10, 10)) as im:
            im.save(self.src, format="PNG")
        self.assertRaises(MetadataError, inspect_jpeg, self.src)

    def test_cmyk_rejected(self):
        with Image.new("CMYK", (10, 10)) as im:
            im.save(self.src)
        self.assertRaises(MetadataError, clean_jpeg, self.src, self.dst)

    def test_examples(self):
        base = Path(__file__).resolve().parents[1] / "examples"
        self.assertTrue(any(f.review for f in inspect_jpeg(base / "metadata_demo.jpg")))
        self.assertFalse(any(f.review for f in inspect_jpeg(base / "clean_demo.jpg")))

    def test_cli_inspect_clean_batch_and_reports(self):
        root = Path(__file__).resolve().parents[1]
        meta_demo = root / "examples" / "metadata_demo.jpg"
        clean_demo = root / "examples" / "clean_demo.jpg"
        cli_out = self.base / "cli_clean.jpg"
        cli_rep = self.base / "cli_report.md"

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"

        res_meta = subprocess.run(
            [sys.executable, str(root / "metadata.py"), "inspect", str(meta_demo), "--only-risk", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_meta.returncode, 1)
        self.assertGreater(json.loads(res_meta.stdout)["review"], 0)

        res_clean_inspect = subprocess.run(
            [sys.executable, str(root / "metadata.py"), "inspect", str(clean_demo), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_clean_inspect.returncode, 0)

        res_clean = subprocess.run(
            [
                sys.executable,
                str(root / "metadata.py"),
                "clean",
                str(meta_demo),
                str(cli_out),
                "--lossless",
                "--report",
                str(cli_rep),
                "--lang",
                "en",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_clean.returncode, 0)
        self.assertTrue(cli_out.exists())
        self.assertTrue(cli_rep.exists())
        self.assertIn("Lossless segment stripping", cli_rep.read_text(encoding="utf-8"))
        self.assertFalse(any(f.review for f in inspect_jpeg(cli_out)))

        # Batch CLI smoke test
        batch_out = self.base / "cli_batch_out"
        batch_rep = self.base / "cli_batch.html"
        res_batch = subprocess.run(
            [
                sys.executable,
                str(root / "metadata.py"),
                "batch",
                str(root / "examples"),
                str(batch_out),
                "--report",
                str(batch_rep),
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_batch.returncode, 0)
        b_payload = json.loads(res_batch.stdout)
        self.assertEqual(b_payload["cleaned"], 2)
        self.assertEqual(b_payload["failed"], 0)
        self.assertTrue(batch_rep.exists())


class MainHelperTests(unittest.TestCase):
    def test_filter_and_sort_fields(self):
        fields = [
            Field("Format", "JPEG", False),
            Field("EXIF: Artist", "Demo", True),
            Field("GPS: Konum (Yaklaşık)", "0.000000° N, 0.000000° E", True),
        ]
        sorted_fields = filter_and_sort_fields(fields, sort_col="status")
        self.assertTrue(sorted_fields[0].review)
        self.assertFalse(sorted_fields[-1].review)

        filtered = filter_and_sort_fields(fields, only_risk=True, search_query="artist")
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0].name, "EXIF: Artist")

    def test_summary_report_headings_i18n_and_formatting(self):
        self.assertEqual(build_summary_text([], False, "Hata"), "İnceleme başarısız")
        self.assertEqual(build_summary_text([], False, None, lang="en"), "No file inspected yet.")
        fields = [
            Field("Format", "JPEG", False),
            Field("EXIF: Make", "Demo", True),
        ]
        self.assertEqual(
            build_summary_text(fields, True, None, visible_count=1),
            "1/2 alan gösteriliyor  |  1 inceleme uyarısı  |  1 teknik bilgi",
        )
        self.assertIn("[Review] EXIF: Make: Demo", build_report_text("demo.jpg", fields, lang="en"))

        self.assertEqual(format_column_heading("status", "status", False, "tr"), "Durum ▲")
        self.assertEqual(format_column_heading("status", "status", True, "en"), "Status ▼")
        self.assertEqual(t("en", "btn_batch"), "Batch Clean…")

        self.assertEqual(truncate_filename("short.jpg", max_len=20), "short.jpg")
        shortened = truncate_filename("a" * 40 + "_photo.jpg", max_len=20)
        self.assertEqual(len(shortened), 20)
        self.assertTrue(shortened.endswith(".jpg"))

        self.assertEqual(format_bytes(512), "512 B")
        self.assertEqual(format_bytes(2048), "2.0 KiB")
        self.assertEqual(format_bytes(2 * 1024 * 1024), "2.00 MiB")

    def test_gui_live_smoke(self):
        if sys.platform != "win32" and not os.environ.get("DISPLAY"):
            self.skipTest("Headless environment without DISPLAY")
        try:
            app_cls = _create_app_class()
        except Exception as exc:
            self.skipTest(f"Tkinter unavailable: {exc}")

        root_dir = Path(__file__).resolve().parents[1]
        meta_demo = root_dir / "examples" / "metadata_demo.jpg"
        with tempfile.TemporaryDirectory() as tmp:
            clean_target = Path(tmp) / "gui_clean.jpg"
            try:
                app = app_cls(initial_image=meta_demo)
            except Exception as exc:
                self.skipTest(f"Tk display initialization failed: {exc}")
            try:
                app.withdraw()
                app.update_idletasks()
                self.assertEqual(app.path, meta_demo)
                self.assertGreater(len(app.tree.get_children()), 10)

                # Test live TR -> EN -> TR language toggle
                app.toggle_language()
                self.assertEqual(app.lang, "en")
                self.assertIn("Inspector", app.title())
                app.toggle_language()
                self.assertEqual(app.lang, "tr")

                # Test search, lossless export, and report readiness
                app.search_var.set("GPS")
                app.update_idletasks()
                self.assertGreater(len(app.tree.get_children()), 0)
                app.clear_search()

                app.lossless_var.set(True)
                self.assertTrue(app.export_to(clean_target))
                self.assertTrue(clean_target.is_file())
                self.assertIsNotNone(app.last_clean_result)
                self.assertTrue(app.last_clean_result.lossless)

                # Open cleaned copy and confirm 0 warnings
                app.open_last_saved()
                self.assertEqual(app.path, clean_target)
                self.assertEqual(sum(f.review for f in app.fields), 0)
            finally:
                app.destroy()


if __name__ == "__main__":
    unittest.main()

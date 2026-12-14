import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageCms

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
    clean_jpeg,
    create_thumbnail,
    format_bytes,
    inspect_jpeg,
)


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
            e[34665] = {
                37510: b"ASCII\x00\x00\x00Hidden user note",  # UserComment
            }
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

    def test_create_thumbnail_applies_orientation(self):
        with create_thumbnail(self.src, max_size=(30, 30)) as thumb:
            self.assertEqual(thumb.mode, "RGB")
            # Original is 20x40 with orientation 6 -> 40x20 -> thumbnail fits 30x15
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

    def test_cli_inspect_clean_and_errors(self):
        root = Path(__file__).resolve().parents[1]
        meta_demo = root / "examples" / "metadata_demo.jpg"
        clean_demo = root / "examples" / "clean_demo.jpg"
        cli_out = self.base / "cli_clean.jpg"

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
        payload = json.loads(res_meta.stdout)
        self.assertGreater(payload["review"], 0)

        res_clean_inspect = subprocess.run(
            [sys.executable, str(root / "metadata.py"), "inspect", str(clean_demo), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_clean_inspect.returncode, 0)

        res_missing = subprocess.run(
            [sys.executable, str(root / "metadata.py"), "inspect", str(self.base / "nope.jpg"), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_missing.returncode, 2)
        self.assertIn("error", json.loads(res_missing.stdout))

        res_clean = subprocess.run(
            [sys.executable, str(root / "metadata.py"), "clean", str(meta_demo), str(cli_out), "-q", "90"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_clean.returncode, 0)
        self.assertTrue(cli_out.exists())
        self.assertFalse(any(f.review for f in inspect_jpeg(cli_out)))

        # Attempting to overwrite the existing output must exit with code 2.
        res_overwrite = subprocess.run(
            [sys.executable, str(root / "metadata.py"), "clean", str(meta_demo), str(cli_out)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            check=False,
        )
        self.assertEqual(res_overwrite.returncode, 2)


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

    def test_summary_report_headings_and_formatting(self):
        self.assertEqual(build_summary_text([], False, "Hata"), "İnceleme başarısız")
        self.assertEqual(build_summary_text([], False, None), "Henüz inceleme yapılmadı.")
        fields = [
            Field("Format", "JPEG", False),
            Field("EXIF: Make", "Demo", True),
        ]
        self.assertEqual(
            build_summary_text(fields, True, None, visible_count=1),
            "1/2 alan gösteriliyor  |  1 inceleme uyarısı  |  1 teknik bilgi",
        )
        report = build_report_text("demo.jpg", fields)
        self.assertIn("[İncele] EXIF: Make: Demo", report)

        self.assertEqual(format_column_heading("status", "status", False), "Durum ▲")
        self.assertEqual(format_column_heading("status", "status", True), "Durum ▼")
        self.assertEqual(format_column_heading("name", "status", False), "Metadata alanı")

        self.assertEqual(truncate_filename("short.jpg", max_len=20), "short.jpg")
        long_name = "a" * 40 + "_photo.jpg"
        shortened = truncate_filename(long_name, max_len=20)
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

                app.search_var.set("GPS")
                app.update_idletasks()
                self.assertGreater(len(app.tree.get_children()), 0)
                self.assertLess(len(app.tree.get_children()), len(app.fields))

                app.clear_search()
                app.only_risk.set(True)
                app.render()
                self.assertTrue(all(f.review for f in filter_and_sort_fields(app.fields, only_risk=True)))

                self.assertTrue(app.export_to(clean_target))
                self.assertTrue(clean_target.is_file())
                self.assertEqual(app.last_saved_path, clean_target)

                app.open_last_saved()
                self.assertEqual(app.path, clean_target)
                self.assertEqual(sum(f.review for f in app.fields), 0)
            finally:
                app.destroy()


if __name__ == "__main__":
    unittest.main()

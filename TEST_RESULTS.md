# Yerel Doğrulama Kayıtları (v1.0.0)

- **Ortam:** Windows 11 / Python 3.13.15 / Pillow 12.3.0 (JPEG, PNG, WebP, AVIF, LittleCMS2) / Tk 8.6 / PyInstaller 6.22.3

```text
test_filter_and_sort_fields (test_metadata.MainHelperTests.test_filter_and_sort_fields) ... ok
test_gui_live_smoke (test_metadata.MainHelperTests.test_gui_live_smoke) ... ok
test_summary_report_headings_i18n_and_formatting (test_metadata.MainHelperTests.test_summary_report_headings_i18n_and_formatting) ... ok
test_avif_and_optional_heic_error (test_metadata.MetadataTests.test_avif_and_optional_heic_error) ... ok
test_batch_clean_and_reports (test_metadata.MetadataTests.test_batch_clean_and_reports) ... ok
test_clean_grayscale_with_orientation (test_metadata.MetadataTests.test_clean_grayscale_with_orientation) ... ok
test_clean_icc_profile_to_srgb_and_corrupt_icc_rejected (test_metadata.MetadataTests.test_clean_icc_profile_to_srgb_and_corrupt_icc_rejected) ... ok
test_clean_orientation_and_original (test_metadata.MetadataTests.test_clean_orientation_and_original) ... ok
test_cli_inspect_clean_batch_and_reports (test_metadata.MetadataTests.test_cli_inspect_clean_batch_and_reports) ... ok
test_cmyk_rejected (test_metadata.MetadataTests.test_cmyk_rejected) ... ok
test_create_thumbnail_applies_orientation (test_metadata.MetadataTests.test_create_thumbnail_applies_orientation) ... ok
test_examples (test_metadata.MetadataTests.test_examples) ... ok
test_file_limit (test_metadata.MetadataTests.test_file_limit) ... ok
test_format_and_extension (test_metadata.MetadataTests.test_format_and_extension) ... ok
test_gps_bytes_ref_and_invalid_values (test_metadata.MetadataTests.test_gps_bytes_ref_and_invalid_values) ... ok
test_inspect_decodes_gps_comment_and_segment_labels (test_metadata.MetadataTests.test_inspect_decodes_gps_comment_and_segment_labels) ... ok
test_inspect_decodes_windows_xp_utf16_and_user_comment (test_metadata.MetadataTests.test_inspect_decodes_windows_xp_utf16_and_user_comment) ... ok
test_invalid_inputs_and_quality (test_metadata.MetadataTests.test_invalid_inputs_and_quality) ... ok
test_lossless_jpeg_pixel_identical_and_orientation_guard (test_metadata.MetadataTests.test_lossless_jpeg_pixel_identical_and_orientation_guard) ... ok
test_no_overwrite (test_metadata.MetadataTests.test_no_overwrite) ... ok
test_pixel_limit (test_metadata.MetadataTests.test_pixel_limit) ... ok
test_png_text_chunks_and_alpha_cleaning (test_metadata.MetadataTests.test_png_text_chunks_and_alpha_cleaning) ... ok
test_selective_copyright_reencode (test_metadata.MetadataTests.test_selective_copyright_reencode) ... ok
test_webp_and_animated_webp_handling (test_metadata.MetadataTests.test_webp_and_animated_webp_handling) ... ok

----------------------------------------------------------------------
Ran 24 tests in 4.26s

OK
```

- `py_compile`: **PASS** (tüm modüller)
- Çoklu format (`JPEG`, `PNG`, `WebP`, `AVIF` + `HEIC` eklenti koruması), kayıpsız JPEG (piksel birebir eşitlik), seçici `Copyright` koruma, toplu klasör temizleme ve Markdown/HTML karşılaştırma raporları: **PASS**
- Canlı Tkinter GUI (`TR/EN`, sürükle-bırak, önizleme, kayıpsız temizleme, `assets/screenshot.png` + `assets/demo.gif`): **PASS**
- Taşınabilir tek dosya `dist/PaylasimFreni.exe` derleme ve canlı başlatma doğrulaması: **PASS**

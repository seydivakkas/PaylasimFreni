# Yerel Doğrulama Kayıtları

- **Ortam:** Windows 11 / Python 3.13.15 / Pillow 12.3.0 / Tk 8.6

```text
test_filter_and_sort_fields (test_metadata.MainHelperTests.test_filter_and_sort_fields) ... ok
test_gui_live_smoke (test_metadata.MainHelperTests.test_gui_live_smoke) ... ok
test_summary_report_headings_and_formatting (test_metadata.MainHelperTests.test_summary_report_headings_and_formatting) ... ok
test_clean_grayscale_with_orientation (test_metadata.MetadataTests.test_clean_grayscale_with_orientation) ... ok
test_clean_icc_profile_to_srgb_and_corrupt_icc_rejected (test_metadata.MetadataTests.test_clean_icc_profile_to_srgb_and_corrupt_icc_rejected) ... ok
test_clean_orientation_and_original (test_metadata.MetadataTests.test_clean_orientation_and_original) ... ok
test_cli_inspect_clean_and_errors (test_metadata.MetadataTests.test_cli_inspect_clean_and_errors) ... ok
test_cmyk_rejected (test_metadata.MetadataTests.test_cmyk_rejected) ... ok
test_create_thumbnail_applies_orientation (test_metadata.MetadataTests.test_create_thumbnail_applies_orientation) ... ok
test_examples (test_metadata.MetadataTests.test_examples) ... ok
test_file_limit (test_metadata.MetadataTests.test_file_limit) ... ok
test_format_and_extension (test_metadata.MetadataTests.test_format_and_extension) ... ok
test_gps_bytes_ref_and_invalid_values (test_metadata.MetadataTests.test_gps_bytes_ref_and_invalid_values) ... ok
test_inspect_decodes_gps_comment_and_segment_labels (test_metadata.MetadataTests.test_inspect_decodes_gps_comment_and_segment_labels) ... ok
test_inspect_decodes_windows_xp_utf16_and_user_comment (test_metadata.MetadataTests.test_inspect_decodes_windows_xp_utf16_and_user_comment) ... ok
test_invalid_inputs_and_quality (test_metadata.MetadataTests.test_invalid_inputs_and_quality) ... ok
test_no_overwrite (test_metadata.MetadataTests.test_no_overwrite) ... ok
test_pixel_limit (test_metadata.MetadataTests.test_pixel_limit) ... ok

----------------------------------------------------------------------
Ran 18 tests in 3.155s

OK
```

- `py_compile`: **PASS** (`main.py`, `metadata.py`, `examples/generate.py`, `tests/test_metadata.py`)
- CLI smoke (`examples/clean_demo.jpg` çıkış kodu `0`, `examples/metadata_demo.jpg` çıkış kodu `1`, `clean` çıktısı `0` inceleme uyarısı doğrulandı): **PASS**
- Canlı Tkinter GUI doğrulaması (`test_gui_live_smoke` + Windows 11 High-DPI canlı pencere ekran görüntüsü ve `assets/demo.gif` kaydı): **PASS**

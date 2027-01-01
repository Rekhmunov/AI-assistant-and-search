from app.services.file_format import content_matches_extension, resolve_upload_extension, sniff_ext_from_bytes


def test_sniff_jpeg():
    assert sniff_ext_from_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 20) == "jpg"


def test_sniff_png():
    assert sniff_ext_from_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20) == "png"


def test_resolve_extension_from_mime_without_ext():
    data = b"\xff\xd8\xff\xe0" + b"\x00" * 100
    assert resolve_upload_extension("blob", "image/jpeg", data) == "jpg"


def test_resolve_extension_heic_sniff():
    data = b"\x00" * 4 + b"ftyp" + b"heic" + b"\x00" * 40
    assert resolve_upload_extension("photo", None, data) == "heic"


def test_rejects_pdf_extension_with_foreign_bytes():
    assert content_matches_extension("pdf", b"<html>not a pdf</html>") is False
    assert content_matches_extension("pdf", b"%PDF-1.4\n") is True


def test_jpeg_bytes_win_over_wrong_photo_extension():
    data = b"\xff\xd8\xff\xe0" + b"\x00" * 20
    assert resolve_upload_extension("photo.png", "image/png", data) == "jpg"
    assert content_matches_extension("jpg", data) is True


def test_text_may_mention_pdf_marker():
    note = "В отчёте указан маркер %PDF внутри текста.\nдальше обычный текст".encode()
    csv = "name,note\nreport,%PDF export\n".encode()
    assert content_matches_extension("txt", note) is True
    assert content_matches_extension("csv", csv) is True
    assert content_matches_extension("pdf", note) is False


def test_utf16_text_with_bom_is_accepted():
    data = "Привет из 1С".encode("utf-16")
    assert content_matches_extension("txt", data) is True
    assert content_matches_extension("csv", data) is True


def test_binary_with_nul_is_not_text():
    assert content_matches_extension("txt", b"hello\x00world") is False


def test_pdf_marker_must_be_at_start():
    assert content_matches_extension("pdf", b"\xef\xbb\xbf  %PDF-1.4\n") is True
    assert content_matches_extension("pdf", b"junk\n%PDF-1.4\n") is False

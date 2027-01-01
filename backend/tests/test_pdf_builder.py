from app.services.doc_gen_schema import DocSection, DocumentStructure
from app.services.pdf_builder import DOCUMENT_DISCLAIMER, GLOSIX_FOOTER, build_pdf_bytes


def test_build_pdf_bytes():
    structure = DocumentStructure(
        title="Тестовый документ",
        sections=[
            DocSection(heading="Раздел 1", paragraphs=["Первый абзац.", "Второй абзац."]),
        ],
        tables=[],
    )
    data = build_pdf_bytes(structure, show_glosix_footer=True)
    assert data.startswith(b"%PDF")
    assert len(data) > 500


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    from io import BytesIO

    reader = PdfReader(BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_pdf_uses_neutral_disclaimer_and_keeps_free_footer():
    structure = DocumentStructure(
        title="Тестовый документ",
        sections=[DocSection(heading="Раздел 1", paragraphs=["Первый абзац."])],
        tables=[],
    )
    free_text = _pdf_text(build_pdf_bytes(structure, show_glosix_footer=True))
    assert DOCUMENT_DISCLAIMER in free_text
    assert "юридическ" not in free_text
    assert GLOSIX_FOOTER in free_text

    pro_text = _pdf_text(build_pdf_bytes(structure, show_glosix_footer=False))
    assert DOCUMENT_DISCLAIMER in pro_text
    assert GLOSIX_FOOTER not in pro_text

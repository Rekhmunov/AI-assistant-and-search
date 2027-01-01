from io import BytesIO

from docx import Document

from app.services.doc_gen_schema import DocumentStructure, DocSection
from app.services.docx_builder import DOCUMENT_DISCLAIMER, GLOSIX_FOOTER, build_docx_bytes


def test_build_docx_bytes():
    data = build_docx_bytes(
        DocumentStructure(title="Тест", sections=[DocSection(heading="Раздел", paragraphs=["Абзац"])]),
        show_glosix_footer=True,
    )
    assert data[:2] == b"PK"
    assert len(data) > 200


def test_docx_uses_neutral_disclaimer_and_keeps_free_footer():
    data = build_docx_bytes(
        DocumentStructure(title="Тест", sections=[DocSection(heading="Раздел", paragraphs=["Абзац"])]),
        show_glosix_footer=True,
    )
    text = "\n".join(p.text for p in Document(BytesIO(data)).paragraphs)
    assert DOCUMENT_DISCLAIMER in text
    assert "юридическ" not in text
    assert GLOSIX_FOOTER in text

    pro = build_docx_bytes(
        DocumentStructure(title="Тест", sections=[DocSection(heading="Раздел", paragraphs=["Абзац"])]),
        show_glosix_footer=False,
    )
    pro_text = "\n".join(p.text for p in Document(BytesIO(pro)).paragraphs)
    assert DOCUMENT_DISCLAIMER in pro_text
    assert GLOSIX_FOOTER not in pro_text

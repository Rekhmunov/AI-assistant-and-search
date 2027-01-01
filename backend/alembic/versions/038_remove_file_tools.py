"""Убрать сжатие, конвертацию и разбиение файлов из промптов и правовых текстов

Revision ID: 038_remove_file_tools
Revises: 037_bot_known_chats
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "038"
down_revision: Union[str, None] = "037"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_REMOVED_LINES = (
    "- PDF: сжать, перевести в JPG, разбить на страницы — после прикрепления файла;\n",
    "- картинка: сжать или собрать в PDF — после прикрепления файла;\n",
)
_OFFER_MARKER = "загрузку и разбор документов и изображений"
_CONSENT_MARKER = "обработка и анализ загруженных документов и изображений"


def _load_html(name: str) -> str:
    backend = Path(__file__).resolve().parents[2]
    return (backend / "app" / "data" / "legal" / name).read_text(encoding="utf-8")


def _publish_if_needed(bind, slug: str, filename: str, marker: str, stale: str) -> None:
    row = bind.execute(
        sa.text(
            """
            SELECT d.id::text, v.content_html
            FROM legal_documents d
            JOIN legal_document_versions v ON v.id = d.current_version_id
            WHERE d.slug = :slug
            """
        ),
        {"slug": slug},
    ).fetchone()
    if not row:
        return
    doc_id, current_html = row
    if stale not in (current_html or ""):
        return
    content_html = _load_html(filename)
    if marker not in content_html:
        return
    max_ver = bind.execute(
        sa.text(
            "SELECT COALESCE(MAX(version_number), 0) FROM legal_document_versions WHERE document_id = :doc_id"
        ),
        {"doc_id": doc_id},
    ).scalar_one()
    version_id = str(uuid.uuid4())
    bind.execute(
        sa.text(
            """
            INSERT INTO legal_document_versions (id, document_id, version_number, content_html)
            VALUES (:id, :doc_id, :ver, :html)
            """
        ),
        {"id": version_id, "doc_id": doc_id, "ver": int(max_ver or 0) + 1, "html": content_html},
    )
    bind.execute(
        sa.text("UPDATE legal_documents SET current_version_id = :vid WHERE id = :doc_id"),
        {"vid": version_id, "doc_id": doc_id},
    )


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT key, value FROM app_settings WHERE key LIKE 'prompt_%'")
    ).fetchall()
    for key, value in rows:
        if not isinstance(value, str):
            continue
        updated = value
        for line in _REMOVED_LINES:
            updated = updated.replace(line, "")
        if updated != value:
            bind.execute(
                sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
                {"key": key, "value": updated},
            )
    _publish_if_needed(bind, "offer", "offer_ru.html", _OFFER_MARKER, "сжатие PDF")
    _publish_if_needed(bind, "pd_consent", "pd_consent_ru.html", _CONSENT_MARKER, "сжатие PDF")


def downgrade() -> None:
    return

"""Убрать агента постинга из сохранённых промптов и оферты

Revision ID: 035_remove_poster_agent
Revises: 034_service_incidents
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "035"
down_revision: Union[str, None] = "034"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OFFER_MARKER = "доступ к агентам MAX: напоминания, учёт затрат и иным."
_OFFER_SLUG = "offer"

_LINE_PATTERNS = (
    re.compile(r"^.*Агент постинга.*$", re.MULTILINE),
    re.compile(r"^.*Постинг — автопубликация.*$", re.MULTILINE),
    re.compile(r"^.*агента «Постинг».*$", re.MULTILINE),
)


def _strip_poster_mentions(text: str) -> str:
    updated = text
    for pattern in _LINE_PATTERNS:
        updated = pattern.sub("", updated)
    updated = updated.replace("«как настроить постинг», ", "")
    updated = updated.replace(", «как настроить постинг»", "")
    updated = updated.replace(" / «умеешь постить»", "")
    updated = updated.replace("постинг, напоминания, учёт затрат", "напоминания, учёт затрат")
    updated = re.sub(r"\n{3,}", "\n\n", updated)
    return updated


def _load_offer_html() -> str:
    backend = Path(__file__).resolve().parents[2]
    return (backend / "app" / "data" / "legal" / "offer_ru.html").read_text(encoding="utf-8")


def _doc_id_by_slug(bind, slug: str) -> str | None:
    row = bind.execute(
        sa.text("SELECT id::text FROM legal_documents WHERE slug = :slug"),
        {"slug": slug},
    ).fetchone()
    return row[0] if row else None


def _version_exists(bind, slug: str, marker: str) -> bool:
    row = bind.execute(
        sa.text(
            """
            SELECT 1
            FROM legal_document_versions v
            JOIN legal_documents d ON d.id = v.document_id
            WHERE d.slug = :slug AND v.content_html LIKE :marker
            LIMIT 1
            """
        ),
        {"slug": slug, "marker": f"%{marker}%"},
    ).fetchone()
    return row is not None


def _publish_offer(bind) -> None:
    if _version_exists(bind, _OFFER_SLUG, _OFFER_MARKER):
        return
    doc_id = _doc_id_by_slug(bind, _OFFER_SLUG)
    if not doc_id:
        return
    content_html = _load_offer_html()
    max_ver = bind.execute(
        sa.text(
            "SELECT COALESCE(MAX(version_number), 0) FROM legal_document_versions WHERE document_id = :doc_id"
        ),
        {"doc_id": doc_id},
    ).scalar_one()
    version_id = str(uuid.uuid4())
    next_ver = int(max_ver or 0) + 1
    bind.execute(
        sa.text(
            """
            INSERT INTO legal_document_versions (id, document_id, version_number, content_html)
            VALUES (:id, :doc_id, :ver, :html)
            """
        ),
        {"id": version_id, "doc_id": doc_id, "ver": next_ver, "html": content_html},
    )
    bind.execute(
        sa.text("UPDATE legal_documents SET current_version_id = :vid WHERE slug = :slug"),
        {"vid": version_id, "slug": _OFFER_SLUG},
    )


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT key, value FROM app_settings WHERE key LIKE 'prompt_%'")
    ).fetchall()
    for key, value in rows:
        if not isinstance(value, str):
            continue
        updated = _strip_poster_mentions(value)
        if updated != value:
            bind.execute(
                sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
                {"key": key, "value": updated},
            )
    _publish_offer(bind)


def downgrade() -> None:
    # Текст промптов и оферты обратно не восстанавливаем: агент постинга снят.
    return

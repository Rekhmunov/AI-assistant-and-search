"""Общая формулировка про готовый документ в сохранённых промптах

Revision ID: 040_document_markdown_prompt
Revises: 039_answer_heading_bold
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "040"
down_revision: Union[str, None] = "039"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = "Полный договор, оферту, заявление или другой готовый документ выдай целиком в одном блоке ```markdown."
_NEW = "Если просят готовый документ, выдай его целиком в одном блоке ```markdown."


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT key, value FROM app_settings WHERE key LIKE 'prompt_%'")
    ).fetchall()
    for key, value in rows:
        if not isinstance(value, str) or _OLD not in value:
            continue
        bind.execute(
            sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
            {"key": key, "value": value.replace(_OLD, _NEW)},
        )


def downgrade() -> None:
    return

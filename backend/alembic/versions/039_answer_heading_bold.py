"""Заголовки разделов в сохранённых промптах ответа

Revision ID: 039_answer_heading_bold
Revises: 038_remove_file_tools
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "039"
down_revision: Union[str, None] = "038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_REPLACEMENTS = (
    (
        "Заголовки разделов — отдельной строкой, без # и **.",
        "Заголовок раздела пиши отдельной строкой: **Название**.",
    ),
    (
        "без заголовков # и без **жирного**.",
        "Заголовок раздела пиши отдельной строкой: **Название**.",
    ),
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
        for old, new in _REPLACEMENTS:
            updated = updated.replace(old, new)
        if updated != value:
            bind.execute(
                sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
                {"key": key, "value": updated},
            )


def downgrade() -> None:
    return

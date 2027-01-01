"""Промпты ответа просят markdown вместо обычного текста

Revision ID: 043_markdown_answer_prompt
Revises: 042_drop_chart_prompt
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "043"
down_revision: Union[str, None] = "042"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_REPLACEMENTS = (
    (
        "Пиши по-русски, обычным текстом. Заголовок раздела пиши отдельной строкой: **Название**.",
        "Отвечай в markdown. Заголовок раздела пиши как ## Название.",
    ),
    (
        "Заголовок раздела пиши отдельной строкой: **Название**.",
        "Отвечай в markdown. Заголовок раздела пиши как ## Название.",
    ),
    (
        "Текст по-русски: абзацы, списки 1. 2. 3. Заголовок раздела пиши отдельной строкой: **Название**.",
        "Текст по-русски в markdown: абзацы, списки, заголовок раздела как ## Название.",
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

"""Сократить список возможностей в сохранённом промпте ответа без поиска

Revision ID: 045
Revises: 044
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "045"
down_revision: Union[str, None] = "044"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_CAPABILITIES = """
Если спрашивают, что умеет Glosix, отвечай только по этому списку:
- поиск в интернете с источниками и готовым ответом;
- разбор прикреплённого документа;
- ответ можно скачать в Word или PDF;
- фото и голосовой ввод доступны на тарифе Pro.
Генерацию и правку картинок не обещай.
Агенты: напоминания и «Мой эксперт» создаются на https://glosix.ru/agents. Личный ассистент включается в боте MAX сам, создавать его на этой странице не нужно."""

_NEW_CAPABILITIES = """
Если спрашивают, что умеет Glosix, отвечай только по этому списку:
- поиск в интернете с источниками, анализ документов и фото, множество агентных задач."""

_STEP_MODE = """
Если просят отвечать по шагам, давай один шаг и спроси, переходить ли к следующему. Следующий шаг давай после подтверждения."""


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT key, value FROM app_settings WHERE key LIKE 'prompt_%answer_direct'")
    ).fetchall()
    for key, value in rows:
        if not isinstance(value, str):
            continue
        updated = value.replace(_OLD_CAPABILITIES, _NEW_CAPABILITIES).replace(_STEP_MODE, "")
        if updated != value:
            bind.execute(
                sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
                {"key": key, "value": updated},
            )


def downgrade() -> None:
    return

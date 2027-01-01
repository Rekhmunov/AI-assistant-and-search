"""Убрать инструкцию про график из сохранённых промптов ответа

Revision ID: 042_drop_chart_prompt
Revises: 041_short_chart_prompt
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "042"
down_revision: Union[str, None] = "041"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_BLOCKS = (
    """
Графики и диаграммы:
Если просят график, кратко поясни и добавь один блок ```chart с JSON без комментариев.
В документе: один блок ```markdown, сразу после него один ```chart.
Не рисуй график символами. Числа только из запроса, файла, источников [n] или истории.
Схема GlosixChart v1: {"type":"bar","title":"Заголовок","labels":["Янв","Фев"],"series":[{"name":"Выручка","values":[12,15]}],"xLabel":"Месяц","yLabel":"млн ₽"}
type: bar, line или pie. Для pie один ряд. Не больше 5 рядов и 30 точек. Подписи на русском.""",
    """
Если просят график, добавь один блок ```chart с JSON: {"type":"bar","labels":["Янв"],"series":[{"name":"Ряд","values":[1]}]}.
type: bar, line или pie. Числа бери только из запроса, файла, источников или истории.""",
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
        for block in _BLOCKS:
            updated = updated.replace(block, "")
        if updated != value:
            bind.execute(
                sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
                {"key": key, "value": updated},
            )


def downgrade() -> None:
    return

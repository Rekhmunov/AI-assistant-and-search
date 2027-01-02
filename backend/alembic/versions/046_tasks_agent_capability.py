"""Упомянуть агента «Поручения» в сохранённых промптах

Revision ID: 046
Revises: 045
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "046"
down_revision: Union[str, None] = "045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = "Агенты: напоминания и «Мой эксперт» создаются на https://glosix.ru/agents."
_NEW = "Агенты: напоминания, «Мой эксперт» и «Поручения» создаются на https://glosix.ru/agents."


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT key, value FROM app_settings WHERE key LIKE 'prompt_%'")).fetchall()
    for key, value in rows:
        if not isinstance(value, str) or _OLD not in value:
            continue
        bind.execute(
            sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
            {"key": key, "value": value.replace(_OLD, _NEW)},
        )


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT key, value FROM app_settings WHERE key LIKE 'prompt_%'")).fetchall()
    for key, value in rows:
        if not isinstance(value, str) or _NEW not in value:
            continue
        bind.execute(
            sa.text("UPDATE app_settings SET value = :value WHERE key = :key"),
            {"key": key, "value": value.replace(_NEW, _OLD)},
        )

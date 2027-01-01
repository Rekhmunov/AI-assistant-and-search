"""Выбор группы для напоминания: бот и пользователь должны быть админами."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.agent.reminder_groups import _GROUP_TYPES, list_reminder_groups


def test_group_types_exclude_dialogs():
    assert "chat" in _GROUP_TYPES
    assert "channel" in _GROUP_TYPES
    assert "dialog" not in _GROUP_TYPES


@pytest.mark.asyncio
async def test_list_reminder_groups_keeps_only_admin_groups(monkeypatch):
    user = SimpleNamespace(max_user_id=77)
    db = MagicMock()

    known = MagicMock()
    known.scalars.return_value.all.return_value = [-100, -200]
    agents = MagicMock()
    agents.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(side_effect=[known, agents])

    bot = MagicMock()

    async def get_chat(chat_id: int):
        return {"chat_id": chat_id, "type": "chat", "title": f"Группа {chat_id}", "status": "active"}

    async def bot_admin(chat_id: int):
        return chat_id == -100

    bot.get_chat = get_chat
    bot.check_bot_is_group_admin = bot_admin

    async def user_admin(_bot, chat_id, _uid):
        return True

    monkeypatch.setattr(
        "app.services.agent.reminder_groups.check_user_is_group_admin",
        user_admin,
    )

    groups = await list_reminder_groups(db, user, bot)  # type: ignore[arg-type]
    assert [g["chat_id"] for g in groups] == [-100]
    assert groups[0]["title"] == "Группа -100"

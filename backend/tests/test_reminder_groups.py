"""Список групп для напоминания не показывает чужие чаты."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.agent.reminder_groups import bot_membership_is_admin, list_reminder_groups


def test_bot_membership_requires_admin_or_owner():
    assert bot_membership_is_admin({"is_admin": True, "is_owner": False}) is True
    assert bot_membership_is_admin({"is_admin": False, "is_owner": True}) is True
    assert bot_membership_is_admin({"is_admin": False, "is_owner": False}) is False
    assert bot_membership_is_admin(None) is None


@pytest.mark.asyncio
async def test_list_hides_groups_where_user_or_bot_is_not_admin(monkeypatch):
    user = SimpleNamespace(max_user_id=77)
    db = MagicMock()
    known = MagicMock()
    known.scalars.return_value.all.return_value = [-100, -200, -300]
    agents = MagicMock()
    agents.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(side_effect=[known, agents])

    bot = MagicMock()

    async def membership(chat_id: int):
        if chat_id == -200:
            return {"is_admin": False, "is_owner": False}
        return {"is_admin": True, "is_owner": False}

    async def get_chat(chat_id: int):
        return {"chat_id": chat_id, "type": "chat", "title": f"Группа {chat_id}", "status": "active"}

    bot.get_bot_chat_membership = membership
    bot.get_chat = get_chat

    async def user_admin(_bot, chat_id, uid):
        assert uid == 77
        return chat_id == -100

    monkeypatch.setattr(
        "app.services.agent.reminder_groups.check_user_is_group_admin",
        user_admin,
    )

    groups = await list_reminder_groups(db, user, bot)  # type: ignore[arg-type]
    assert groups == [{"chat_id": -100, "title": "Группа -100"}]

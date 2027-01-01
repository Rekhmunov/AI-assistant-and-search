"""Групповое напоминание сохраняется только если админы и бот, и пользователь."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api.agent import _check_group_reminder_ownership


@pytest.mark.asyncio
async def test_group_reminder_requires_bot_admin(monkeypatch):
    bot = SimpleNamespace(check_bot_is_group_admin=AsyncMock(return_value=False))
    user = SimpleNamespace(max_user_id=15)
    monkeypatch.setattr(
        "app.services.agent.max_group.check_user_is_group_admin",
        AsyncMock(return_value=True),
    )

    with pytest.raises(HTTPException) as exc:
        await _check_group_reminder_ownership(bot, user, -100)  # type: ignore[arg-type]
    assert exc.value.status_code == 403
    assert "Бот не является администратором" in str(exc.value.detail)


@pytest.mark.asyncio
async def test_group_reminder_requires_user_admin(monkeypatch):
    bot = SimpleNamespace(check_bot_is_group_admin=AsyncMock(return_value=True))
    user = SimpleNamespace(max_user_id=15)
    monkeypatch.setattr(
        "app.services.agent.max_group.check_user_is_group_admin",
        AsyncMock(return_value=False),
    )

    with pytest.raises(HTTPException) as exc:
        await _check_group_reminder_ownership(bot, user, -100)  # type: ignore[arg-type]
    assert exc.value.status_code == 403
    assert "Вы не являетесь администратором" in str(exc.value.detail)


@pytest.mark.asyncio
async def test_group_reminder_allows_when_both_are_admins(monkeypatch):
    bot = SimpleNamespace(check_bot_is_group_admin=AsyncMock(return_value=True))
    user = SimpleNamespace(max_user_id=15)
    monkeypatch.setattr(
        "app.services.agent.max_group.check_user_is_group_admin",
        AsyncMock(return_value=True),
    )

    await _check_group_reminder_ownership(bot, user, -100)  # type: ignore[arg-type]

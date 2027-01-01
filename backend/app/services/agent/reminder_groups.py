"""Группы, которые можно выбрать для напоминания: бот сейчас админ, пользователь тоже админ."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import AgentInstance
from app.models.bot_known_chat import BotKnownChat
from app.models.user import User
from app.services.agent.max_group import check_user_is_group_admin
from app.services.bot import MaxBotService

logger = logging.getLogger(__name__)

_GROUP_TYPES = frozenset({"chat", "channel", "group"})
_CHECK_LIMIT = 40
_CHECK_CONCURRENCY = 4


async def remember_bot_chat(
    db: AsyncSession,
    chat_id: int,
    *,
    title: str | None = None,
    chat_type: str | None = None,
) -> None:
    row = await db.get(BotKnownChat, int(chat_id))
    if row is None:
        db.add(
            BotKnownChat(
                chat_id=int(chat_id),
                title=(title or None),
                chat_type=(chat_type or None),
            )
        )
        return
    if title:
        row.title = title[:256]
    if chat_type:
        row.chat_type = chat_type[:32]


async def forget_bot_chat(db: AsyncSession, chat_id: int) -> None:
    row = await db.get(BotKnownChat, int(chat_id))
    if row is not None:
        await db.delete(row)


async def _candidate_chat_ids(db: AsyncSession) -> list[int]:
    seen: set[int] = set()
    ordered: list[int] = []

    known = await db.execute(select(BotKnownChat.chat_id).order_by(BotKnownChat.updated_at.desc()))
    for chat_id in known.scalars().all():
        cid = int(chat_id)
        if cid not in seen:
            seen.add(cid)
            ordered.append(cid)

    agents = await db.execute(
        select(AgentInstance.max_chat_id).where(AgentInstance.max_chat_id.isnot(None))
    )
    for chat_id in agents.scalars().all():
        if chat_id is None:
            continue
        cid = int(chat_id)
        if cid not in seen:
            seen.add(cid)
            ordered.append(cid)
    return ordered[:_CHECK_LIMIT]


async def list_reminder_groups(db: AsyncSession, user: User, bot: MaxBotService | None = None) -> list[dict[str, Any]]:
    """Группы, где бот и текущий пользователь сейчас администраторы."""
    if not user.max_user_id:
        return []
    bot = bot or MaxBotService()
    chat_ids = await _candidate_chat_ids(db)
    if not chat_ids:
        return []

    sem = asyncio.Semaphore(_CHECK_CONCURRENCY)

    async def _check(chat_id: int) -> dict[str, Any] | None:
        async with sem:
            chat = await bot.get_chat(chat_id)
            if not isinstance(chat, dict):
                return None
            status = str(chat.get("status") or "").lower()
            if status in {"removed", "left", "closed"}:
                return None
            chat_type = str(chat.get("type") or "").lower()
            if chat_type and chat_type not in _GROUP_TYPES:
                return None
            bot_admin = await bot.check_bot_is_group_admin(chat_id)
            if bot_admin is not True:
                return None
            user_admin = await check_user_is_group_admin(bot, chat_id, int(user.max_user_id))
            if user_admin is not True:
                return None
            title = str(chat.get("title") or "").strip() or f"Группа {chat_id}"
            return {"chat_id": chat_id, "title": title, "type": chat_type or "chat"}

    results = await asyncio.gather(*(_check(cid) for cid in chat_ids), return_exceptions=True)
    groups: list[dict[str, Any]] = []
    for item in results:
        if isinstance(item, Exception):
            logger.warning("reminder group check failed: %s", item)
            continue
        if item:
            groups.append(item)
    groups.sort(key=lambda row: str(row["title"]).lower())
    return groups

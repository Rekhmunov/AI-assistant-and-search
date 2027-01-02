"""Поручения: сообщения группы копятся без LLM, таблица собирается пачкой."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.models.agent import AgentInstance, AgentStatus
from app.models.user import User
from app.services.agent.agent_records import query_records, store_record
from app.services.xlsx_builder import build_report_xlsx_bytes

logger = logging.getLogger(__name__)

TASK_ROLE = "group_task"
BUFFER_LIMIT = 300
BATCH_LIMIT = 40
PROCESSED_LIMIT = 1000
INSTRUCTION_LIMIT = 4000
_WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _cfg(agent: AgentInstance) -> dict[str, Any]:
    return dict(agent.config or {})


def _save_cfg(agent: AgentInstance, cfg: dict[str, Any]) -> None:
    agent.config = cfg
    flag_modified(agent, "config")


def append_task_message(
    agent: AgentInstance,
    *,
    text: str,
    author: str,
    message_id: str | None,
) -> bool:
    """Кладёт сообщение в буфер поручения. Модель здесь не вызывается."""
    clean = (text or "").strip()
    if not clean or author == "bot":
        return False
    cfg = _cfg(agent)
    buffer = list(cfg.get("message_buffer") or [])
    mid = (message_id or "").strip()
    if mid and any(str(item.get("message_id") or "") == mid for item in buffer):
        return False
    buffer.append(
        {
            "message_id": mid,
            "author": (author or "")[:120],
            "text": clean[:2000],
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )
    cfg["message_buffer"] = buffer[-BUFFER_LIMIT:]
    _save_cfg(agent, cfg)
    return True


async def append_group_task_message(
    db: AsyncSession,
    *,
    chat_id: int,
    text: str,
    author: str,
    message_id: str | None,
) -> int:
    result = await db.execute(
        select(AgentInstance).where(
            AgentInstance.status == AgentStatus.ACTIVE.value,
            AgentInstance.role == TASK_ROLE,
            AgentInstance.max_chat_id == chat_id,
        )
    )
    updated = 0
    for agent in result.scalars().all():
        if append_task_message(agent, text=text, author=author, message_id=message_id):
            updated += 1
    return updated


def pending_messages(agent: AgentInstance) -> list[dict[str, Any]]:
    cfg = _cfg(agent)
    processed = {str(item) for item in (cfg.get("processed_message_ids") or []) if item}
    pending: list[dict[str, Any]] = []
    for item in cfg.get("message_buffer") or []:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("message_id") or "")
        if mid and mid in processed:
            continue
        pending.append(item)
    return pending


def parse_task_result(raw: str) -> tuple[list[str], list[dict[str, Any]]]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Модель не вернула таблицу")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("Модель не вернула таблицу")
    columns = [str(col).strip()[:80] for col in (data.get("columns") or []) if str(col).strip()]
    rows_in = data.get("rows") or []
    if not isinstance(rows_in, list):
        raise ValueError("Модель не вернула строки таблицы")
    rows: list[dict[str, Any]] = []
    for item in rows_in:
        if not isinstance(item, dict):
            continue
        row = {str(key)[:80]: item[key] for key in item if not str(key).startswith("_")}
        message_id = str(item.get("_message_id") or item.get("message_id") or "").strip()
        if message_id:
            row["_message_id"] = message_id[:128]
        if any(str(value).strip() for key, value in row.items() if key != "_message_id"):
            rows.append(row)
    if not columns:
        for row in rows:
            for key in row:
                if key != "_message_id" and key not in columns:
                    columns.append(key)
    return columns[:12], rows


def _task_prompt(agent: AgentInstance, messages: list[dict[str, Any]]) -> str:
    cfg = _cfg(agent)
    instruction = str(cfg.get("task_instruction") or "").strip()
    columns = str(cfg.get("task_columns") or "").strip()
    lines = []
    for index, item in enumerate(messages, start=1):
        lines.append(
            f"{index}. id={item.get('message_id') or '-'} | {item.get('author') or 'участник'} | "
            f"{item.get('at') or ''} | {item.get('text') or ''}"
        )
    columns_line = columns or "определи колонки сам по поручению"
    return (
        "Разбери сообщения группы по поручению. Верни только JSON без пояснений.\n"
        f"Поручение: {instruction}\n"
        f"Колонки: {columns_line}\n"
        "Бери только сообщения, которые относятся к поручению. Не выдумывай значения. "
        "Если данных нет, не добавляй строку.\n"
        'Формат: {"columns":["..."],"rows":[{"колонка":"значение","_message_id":"id сообщения"}]}\n'
        "Сообщения:\n" + "\n".join(lines)
    )


def next_task_run(
    *,
    schedule: str,
    time_hm: str,
    weekday: str,
    tz_name: str,
    now: datetime | None = None,
) -> datetime | None:
    if schedule not in {"daily", "weekly"}:
        return None
    try:
        tz = ZoneInfo(tz_name or "Europe/Moscow")
    except Exception:
        tz = ZoneInfo("Europe/Moscow")
    current = (now or datetime.now(timezone.utc)).astimezone(tz)
    hour, minute = 18, 0
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", (time_hm or "").strip())
    if match:
        hour = min(23, int(match.group(1)))
        minute = min(59, int(match.group(2)))
    candidate = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if schedule == "daily":
        if candidate <= current:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc)
    target = _WEEKDAYS.get(weekday or "fri", 4)
    days = (target - candidate.weekday()) % 7
    candidate = candidate + timedelta(days=days)
    if candidate <= current:
        candidate += timedelta(days=7)
    return candidate.astimezone(timezone.utc)


def task_rows(agent: AgentInstance) -> list[dict[str, Any]]:
    return query_records(agent, "rows", limit=5000)


def task_xlsx_bytes(agent: AgentInstance) -> bytes:
    cfg = _cfg(agent)
    columns = [str(col) for col in (cfg.get("task_result_columns") or []) if str(col).strip()]
    rows = task_rows(agent)
    if not columns:
        for row in rows:
            for key in row:
                if not str(key).startswith("_") and key not in columns:
                    columns.append(str(key))
    table = [[str(row.get(col) or "") for col in columns] for row in rows]
    title = str(cfg.get("task_name") or "Поручение")[:31] or "Поручение"
    return build_report_xlsx_bytes(columns or ["Результат"], table, sheet_name=title)


async def collect_task(
    db: AsyncSession,
    agent: AgentInstance,
    user: User,
    redis_client,
) -> dict[str, Any]:
    """Один LLM-запрос на пачку новых сообщений поручения."""
    from app.core.limiter import RateLimiter
    from app.services.providers.factory import resolve_lite_llm
    from app.services.usage_billing import (
        AccountLimitExceeded,
        bind_account_billing,
        reset_account_billing,
    )

    pending = pending_messages(agent)[:BATCH_LIMIT]
    if not pending:
        cfg = _cfg(agent)
        nxt = next_task_run(
            schedule=str(cfg.get("task_schedule") or "manual"),
            time_hm=str(cfg.get("task_time") or "18:00"),
            weekday=str(cfg.get("task_weekday") or "fri"),
            tz_name=str(cfg.get("timezone") or "Europe/Moscow"),
        )
        if nxt:
            cfg["task_next_run_at"] = nxt.isoformat()
            cfg["task_last_error"] = ""
            _save_cfg(agent, cfg)
        return {"processed": 0, "added": 0, "pending": 0, "message": "Новых сообщений нет."}

    limiter = RateLimiter(redis_client)
    token = bind_account_billing(user, limiter)
    try:
        llm = await resolve_lite_llm(db, redis_client)
        raw = await llm.complete_text(
            [
                {"role": "system", "content": "Ты разбираешь сообщения и возвращаешь только JSON."},
                {"role": "user", "content": _task_prompt(agent, pending)},
            ],
            max_tokens=2500,
            temperature=0.1,
        )
        columns, rows = parse_task_result(raw)
    except AccountLimitExceeded:
        raise
    except Exception:
        logger.exception("Task collect failed agent=%s", agent.id)
        raise
    finally:
        reset_account_billing(token)

    cfg = _cfg(agent)
    known_ids = {
        str(row.get("_message_id") or "")
        for row in task_rows(agent)
        if row.get("_message_id")
    }
    added = 0
    for row in rows:
        mid = str(row.get("_message_id") or "")
        if mid and mid in known_ids:
            continue
        store_record(agent, "rows", row, author=str(row.get("author") or ""), chat_id=agent.max_chat_id)
        if mid:
            known_ids.add(mid)
        added += 1

    processed = [str(item) for item in (cfg.get("processed_message_ids") or []) if item]
    for item in pending:
        mid = str(item.get("message_id") or "")
        if mid and mid not in processed:
            processed.append(mid)
    cfg = _cfg(agent)
    cfg["processed_message_ids"] = processed[-PROCESSED_LIMIT:]
    if columns:
        cfg["task_result_columns"] = columns
    cfg["task_last_collect_at"] = datetime.now(timezone.utc).isoformat()
    cfg["task_last_error"] = ""
    schedule = str(cfg.get("task_schedule") or "manual")
    nxt = next_task_run(
        schedule=schedule,
        time_hm=str(cfg.get("task_time") or "18:00"),
        weekday=str(cfg.get("task_weekday") or "fri"),
        tz_name=str(cfg.get("timezone") or "Europe/Moscow"),
    )
    cfg["task_next_run_at"] = nxt.isoformat() if nxt else ""
    _save_cfg(agent, cfg)
    left = max(0, len(pending_messages(agent)))
    return {
        "processed": len(pending),
        "added": added,
        "pending": left,
        "message": f"Разобрано сообщений: {len(pending)}. Добавлено строк: {added}.",
    }


async def dispatch_due_tasks(db: AsyncSession, redis_client, *, limit: int = 20) -> int:
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(AgentInstance).where(
            AgentInstance.status == AgentStatus.ACTIVE.value,
            AgentInstance.role == TASK_ROLE,
        )
    )
    done = 0
    for agent in result.scalars().all():
        if done >= limit:
            break
        cfg = _cfg(agent)
        if str(cfg.get("task_schedule") or "manual") not in {"daily", "weekly"}:
            continue
        raw_next = str(cfg.get("task_next_run_at") or "")
        if not raw_next:
            continue
        try:
            due_at = datetime.fromisoformat(raw_next)
        except ValueError:
            continue
        if due_at.tzinfo is None:
            due_at = due_at.replace(tzinfo=timezone.utc)
        if due_at > now:
            continue
        user = await db.get(User, agent.user_id)
        if user is None:
            continue
        try:
            await collect_task(db, agent, user, redis_client)
            done += 1
        except Exception as exc:
            logger.warning("Scheduled task collect failed agent=%s: %s", agent.id, exc)
            cfg = _cfg(agent)
            cfg["task_last_error"] = str(exc)[:300]
            cfg["task_next_run_at"] = (now + timedelta(hours=1)).isoformat()
            _save_cfg(agent, cfg)
    return done

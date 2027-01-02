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
    if hasattr(agent, "_sa_instance_state"):
        flag_modified(agent, "config")


def task_chat_ids(agent: AgentInstance) -> list[int]:
    cfg = _cfg(agent)
    ids: list[int] = []
    for raw in cfg.get("max_chat_ids") or []:
        try:
            chat_id = int(raw)
        except (TypeError, ValueError):
            continue
        if chat_id not in ids:
            ids.append(chat_id)
    if agent.max_chat_id and int(agent.max_chat_id) not in ids:
        ids.append(int(agent.max_chat_id))
    return ids


def task_group_title(agent: AgentInstance, chat_id: int | None) -> str:
    cfg = _cfg(agent)
    titles = cfg.get("group_titles") if isinstance(cfg.get("group_titles"), dict) else {}
    if chat_id is not None and str(chat_id) in titles:
        return str(titles[str(chat_id)])
    return str(cfg.get("group_title") or "")


def message_key(chat_id: int | None, message_id: str | None) -> str:
    mid = (message_id or "").strip()
    if not mid:
        return ""
    if chat_id is None:
        return mid
    return f"{int(chat_id)}:{mid}"


def append_task_message(
    agent: AgentInstance,
    *,
    text: str,
    author: str,
    message_id: str | None,
    images: list[dict[str, str]] | None = None,
    chat_id: int | None = None,
    group_title: str = "",
) -> bool:
    """Кладёт сообщение в буфер поручения. Модель здесь не вызывается."""
    clean = (text or "").strip()
    saved_images = [item for item in (images or []) if item.get("storage_key")]
    if (not clean and not saved_images) or author == "bot":
        return False
    cfg = _cfg(agent)
    buffer = list(cfg.get("message_buffer") or [])
    mid = (message_id or "").strip()
    key = message_key(chat_id, mid)
    if key and any(message_key(item.get("chat_id"), item.get("message_id")) == key for item in buffer):
        return False
    buffer.append(
        {
            "message_id": mid,
            "chat_id": chat_id,
            "group_title": (group_title or "")[:120],
            "author": (author or "")[:120],
            "text": clean[:2000],
            "images": saved_images[:4],
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )
    cfg["message_buffer"] = buffer[-BUFFER_LIMIT:]
    _save_cfg(agent, cfg)
    return True


async def _store_message_images(payload: dict[str, Any] | None, user_id, message_id: str | None) -> list[dict[str, str]]:
    if not payload:
        return []
    from uuid import uuid4
    import base64

    from app.services.agent.max_media import load_message_vision_images, message_has_images
    from app.services.upload_storage import save_upload_bytes

    if not message_has_images(payload):
        return []
    loaded = await load_message_vision_images(payload, message_id_value=message_id)
    saved: list[dict[str, str]] = []
    for image in loaded[:4]:
        try:
            data = base64.b64decode(image.data_base64)
        except Exception:
            continue
        if not data or len(data) > 8 * 1024 * 1024:
            continue
        ext = "png" if "png" in image.media_type else "webp" if "webp" in image.media_type else "jpg"
        key = save_upload_bytes(user_id, uuid4(), data, ext)
        saved.append({"storage_key": key, "media_type": image.media_type})
    return saved


async def append_group_task_message(
    db: AsyncSession,
    *,
    chat_id: int,
    text: str,
    author: str,
    message_id: str | None,
    payload: dict[str, Any] | None = None,
) -> int:
    result = await db.execute(
        select(AgentInstance).where(
            AgentInstance.status == AgentStatus.ACTIVE.value,
            AgentInstance.role == TASK_ROLE,
        )
    )
    agents = [agent for agent in result.scalars().all() if chat_id in task_chat_ids(agent)]
    if not agents:
        return 0
    updated = 0
    for agent in agents:
        images = await _store_message_images(payload, agent.user_id, message_id)
        if append_task_message(
            agent,
            text=text,
            author=author,
            message_id=message_id,
            images=images,
            chat_id=chat_id,
            group_title=task_group_title(agent, chat_id),
        ):
            updated += 1
        else:
            from app.services.upload_storage import delete_upload_bytes

            for image in images:
                delete_upload_bytes(image.get("storage_key"))
    return updated


def pending_messages(agent: AgentInstance) -> list[dict[str, Any]]:
    cfg = _cfg(agent)
    processed = {str(item) for item in (cfg.get("processed_message_ids") or []) if item}
    pending: list[dict[str, Any]] = []
    for item in cfg.get("message_buffer") or []:
        if not isinstance(item, dict):
            continue
        mid = message_key(item.get("chat_id"), item.get("message_id")) or str(item.get("message_id") or "")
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


IMAGE_BATCH_LIMIT = 8


def _batch_for_collect(pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    batch: list[dict[str, Any]] = []
    image_count = 0
    for item in pending[:BATCH_LIMIT]:
        count = len(item.get("images") or [])
        if count and image_count + count > IMAGE_BATCH_LIMIT:
            break
        batch.append(item)
        image_count += count
    return batch


def _load_batch_images(messages: list[dict[str, Any]]) -> list[Any]:
    import base64

    from app.services.attachment_bundle import VisionImage
    from app.services.upload_storage import load_upload_bytes

    images: list[Any] = []
    for item in messages:
        for image in item.get("images") or []:
            if not isinstance(image, dict):
                continue
            data = load_upload_bytes(str(image.get("storage_key") or ""))
            if not data:
                continue
            media_type = str(image.get("media_type") or "image/jpeg")
            images.append(
                VisionImage(
                    filename="task-image",
                    media_type=media_type,
                    data_base64=base64.b64encode(data).decode("ascii"),
                )
            )
    return images


def _delete_message_images(messages: list[dict[str, Any]]) -> None:
    from app.services.upload_storage import delete_upload_bytes

    for item in messages:
        for image in item.get("images") or []:
            if isinstance(image, dict):
                delete_upload_bytes(str(image.get("storage_key") or ""))


async def _complete_task_vision(prompt: str, images: list[Any]) -> str:
    from app.core.config import get_settings
    from app.services.deepseek import DeepSeekProvider

    settings = get_settings()
    if not settings.deepseek_configured:
        raise ValueError("Разбор картинок сейчас недоступен")
    provider = DeepSeekProvider(settings)
    return await provider.complete_vision_text(
        "Ты разбираешь сообщения и картинки и возвращаешь только JSON.",
        prompt,
        images,
        max_tokens=2500,
    )


def _task_prompt(agent: AgentInstance, messages: list[dict[str, Any]]) -> str:
    cfg = _cfg(agent)
    instruction = str(cfg.get("task_instruction") or "").strip()
    rules = str(cfg.get("task_rules") or "").strip()
    columns = str(cfg.get("task_columns") or "").strip()
    lines = []
    for index, item in enumerate(messages, start=1):
        image_count = len(item.get("images") or [])
        image_note = f" | картинок: {image_count}" if image_count else ""
        lines.append(
            f"{index}. id={message_key(item.get('chat_id'), item.get('message_id')) or item.get('message_id') or '-'} | группа={item.get('group_title') or '-'} | "
            f"{item.get('author') or 'участник'} | {item.get('at') or ''} | "
            f"{item.get('text') or '(без текста)'}{image_note}"
        )
    columns_line = columns or "определи колонки сам по поручению"
    return (
        "Разбери сообщения группы по поручению. Верни только JSON без пояснений.\n"
        f"Поручение: {instruction}\n"
        f"Как читать и что записывать: {rules or 'следуй поручению'}\n"
        f"Колонки: {columns_line}\n"
        "Сообщения могут быть из разных групп и в разных форматах. "
        "Бери только то, что относится к поручению. Не выдумывай значения. "
        "Если на одной картинке несколько позиций, юрлиц или вариантов товара, сделай отдельную строку на каждую. "
        "Если остатки или другие данные есть на картинке, прочитай их с изображения. "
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

    pending = _batch_for_collect(pending_messages(agent))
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
        prompt = _task_prompt(agent, pending)
        images = _load_batch_images(pending)
        if images:
            raw = await _complete_task_vision(prompt, images)
        else:
            llm = await resolve_lite_llm(db, redis_client)
            raw = await llm.complete_text(
                [
                    {"role": "system", "content": "Ты разбираешь сообщения и возвращаешь только JSON."},
                    {"role": "user", "content": prompt},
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
    processed_before = {str(item) for item in (cfg.get("processed_message_ids") or []) if item}
    by_message = {}
    for item in pending:
        raw_id = str(item.get("message_id") or "")
        composite = message_key(item.get("chat_id"), raw_id)
        if composite:
            by_message[composite] = item
        if raw_id and raw_id not in by_message:
            by_message[raw_id] = item
    added = 0
    for row in rows:
        mid = str(row.get("_message_id") or "")
        source = by_message.get(mid)
        if source:
            key = message_key(source.get("chat_id"), mid)
            if key and key in processed_before:
                continue
            if source.get("group_title") and not row.get("Группа"):
                row["Группа"] = source.get("group_title")
            chat_id = source.get("chat_id")
        else:
            chat_id = agent.max_chat_id
        store_record(
            agent,
            "rows",
            row,
            author=str(row.get("author") or ""),
            chat_id=int(chat_id) if chat_id else agent.max_chat_id,
        )
        added += 1

    processed = [str(item) for item in (cfg.get("processed_message_ids") or []) if item]
    for item in pending:
        mid = message_key(item.get("chat_id"), item.get("message_id")) or str(item.get("message_id") or "")
        if mid and mid not in processed:
            processed.append(mid)
    cfg = _cfg(agent)
    cfg["processed_message_ids"] = processed[-PROCESSED_LIMIT:]
    if columns:
        if any(isinstance(row, dict) and row.get("Группа") for row in task_rows(agent)) and "Группа" not in columns:
            columns = ["Группа", *columns]
        cfg["task_result_columns"] = columns
    _delete_message_images(pending)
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

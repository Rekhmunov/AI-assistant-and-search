"""Маршрутизация запроса через LLM: выбор потока сервиса без длинных regex-правил."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Literal

from app.models.user import Plan
from app.services.doc_gen_context import refers_to_prior_answer
from app.services.doc_gen_routing import wants_document_generation
from app.services.prompts.router_defaults import FLOW_ROUTER_SYSTEM
from app.services.providers.factory import ChatLLM
from app.services.search_query import normalize_user_query
from app.services.thread_context import ThreadContext, format_history_compact

logger = logging.getLogger(__name__)

ServiceFlow = Literal[
    "search_rag",
    "chat",
    "image_generate",
    "image_edit",
    "image_compose",
    "export_chat_document",
    "compress_pdf",
    "convert_pdf",
    "compress_image",
    "image_to_pdf",
    "split_pdf",
    "create_reminder",
    "scan_document",
]

_FLOW_JSON_RE = re.compile(r"\{[\s\S]*\}")

# ─────────────────────────────────────────────────────────────────────────────
# Упрощённый роутер для Pro + Perplexity
# Perplexity сам решает искать или нет — нам важно только отличить
# текстовый запрос от спецопераций (картинки, видео, файлы).
# ─────────────────────────────────────────────────────────────────────────────
_PERPLEXITY_ROUTER_SYSTEM = """Ты маршрутизатор запросов. Определи категорию.

Верни ТОЛЬКО JSON без markdown:
{
  "flow": "perplexity" | "chat" | "image_generate" | "image_edit" | "image_compose" | "export_chat_document" | "compress_pdf" | "convert_pdf" | "compress_image" | "image_to_pdf" | "split_pdf" | "create_reminder",
  "reason": "кратко по-русски"
}

Категории:
- perplexity — ВСЁ по умолчанию: вопросы, поиск, анализ, написание текста, код, советы, переводы, объяснения. Сюда относится подавляющее большинство запросов.
- chat — ТОЛЬКО вопросы о возможностях ЭТОГО сервиса (Glosix):
    • «умеешь ли ты X», «можешь ли ты X», «ты умеешь Y»
    • «что ты умеешь», «какие у тебя возможности», «что поддерживаешь»
    • «можешь сжать PDF», «умеешь конвертировать», «можешь нарисовать» — без прикреплённого файла
    НЕ путать с реальными задачами — если пользователь прикрепил файл и просит сжать → compress_pdf.
- image_generate — нарисовать/сгенерировать новое изображение. Маркеры: «нарисуй», «сгенерируй картинку».
- image_edit — изменить уже существующее в треде изображение.
- image_compose — объединить 2+ прикреплённых изображения.
- export_chat_document — оформить написанный в треде текст как документ.
- compress_pdf / convert_pdf / split_pdf — ТОЛЬКО когда прикреплён файл И есть явная команда.
- compress_image / image_to_pdf — ТОЛЬКО когда прикреплён файл И есть явная команда.
- create_reminder — пользователь просит создать напоминание для себя с конкретным временем/интервалом.
  Маркеры: «напомни мне», «поставь напоминание», «напомни завтра/через час/в 15:00».
  НЕ использовать для вопросов о возможностях (→ chat).

При сомнении → perplexity."""

_PERPLEXITY_ROUTER_JSON_RE = re.compile(r"\{[\s\S]*\}")


@dataclass
class LlmFlowDecision:
    flow: ServiceFlow
    needs_search: bool
    answer_model: Literal["lite", "pro"]
    reason: str
    force_yandex: bool = False


_ROUTER_SYSTEM = FLOW_ROUTER_SYSTEM


def _parse_flow_response(raw: str) -> LlmFlowDecision | None:
    text = (raw or "").strip()
    match = _FLOW_JSON_RE.search(text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    flow = str(data.get("flow") or "").strip()
    # legacy: document_file → chat
    if flow == "document_file":
        flow = "chat"
    if flow not in (
        "search_rag",
        "chat",
        "image_generate",
        "image_edit",
        "image_compose",
        "export_chat_document",
        "compress_pdf",
        "convert_pdf",
        "compress_image",
        "image_to_pdf",
        "split_pdf",
        "create_reminder",
    ):
        return None
    needs_search = bool(data.get("needs_search"))
    model = str(data.get("answer_model") or "lite").strip()
    if model not in ("lite", "pro"):
        model = "lite"
    reason = str(data.get("reason") or "llm_router")[:200]
    force_yandex = bool(data.get("force_yandex", False))
    return LlmFlowDecision(
        flow=flow,  # type: ignore[arg-type]
        needs_search=needs_search,
        answer_model=model,  # type: ignore[arg-type]
        reason=reason,
        force_yandex=force_yandex,
    )


def _normalize_flow(
    query: str,
    decision: LlmFlowDecision,
    user_plan: Plan,
    *,
    has_thread_history: bool,
) -> LlmFlowDecision:
    # Единственная техническая корректировка:
    # search_rag + needs_search=false логически противоречиво.
    if decision.flow == "search_rag" and not decision.needs_search:
        decision.needs_search = True
    return decision


async def _router_system_prompt(llm: ChatLLM) -> str:
    store = getattr(llm, "prompts", None)
    if store is None:
        return _ROUTER_SYSTEM
    text = await store.get("flow_router_system", default=_ROUTER_SYSTEM)
    cleaned = str(text or "").strip()
    return cleaned or _ROUTER_SYSTEM


async def resolve_service_flow(
    llm: ChatLLM,
    query: str,
    ctx: ThreadContext,
    *,
    has_attachments: bool,
    user_plan: Plan,
) -> LlmFlowDecision:
    """LLM выбирает поток; при ошибке — безопасный search_rag."""
    q = normalize_user_query(query)

    history = format_history_compact(ctx.history, max_turns=3, max_chars=400)
    user_block = f"Запрос пользователя:\n{q}"
    if has_attachments:
        user_block += "\n[К сообщению прикреплены файлы/фото]"
    if history:
        user_block += f"\n\nКонтекст треда:\n{history}"
    if ctx.is_continuation:
        user_block += "\n(есть предыдущие сообщения в треде)"

    messages = [
        {"role": "system", "text": await _router_system_prompt(llm)},
        {"role": "user", "text": user_block},
    ]
    try:
        raw = await llm.complete_text(
            messages,
            model="lite",
            max_tokens=256,
            temperature=0.0,
        )
        parsed = _parse_flow_response(raw)
        logger.warning(
            "FLOW_ROUTER raw=%s parsed_flow=%s parsed_needs_search=%s",
            (raw or "")[:200],
            parsed.flow if parsed else None,
            parsed.needs_search if parsed else None,
        )
        if parsed:
            parsed = _normalize_flow(
                q,
                parsed,
                user_plan,
                has_thread_history=ctx.is_continuation,
            )
            if user_plan != Plan.PRO:
                parsed.answer_model = "lite"
            return parsed
    except Exception:
        logger.exception("llm flow router failed")

    fallback = LlmFlowDecision(
        flow="search_rag",
        needs_search=True,
        answer_model="lite",
        reason="llm_router_fallback",
    )
    return _normalize_flow(
        q,
        fallback,
        user_plan,
        has_thread_history=ctx.is_continuation,
    )


async def resolve_service_flow_perplexity_pro(
    llm: ChatLLM,
    query: str,
    ctx: ThreadContext,
    *,
    has_attachments: bool,
    attachment_types: list[str] | None = None,
) -> LlmFlowDecision:
    """
    Упрощённый роутер для Pro-пользователей с провайдером Perplexity.
    Perplexity сам решает искать или нет — нам нужно только отличить
    текстовый запрос от спецопераций (картинки/видео/файлы).
    """
    q = normalize_user_query(query)
    history = format_history_compact(ctx.history, max_turns=3, max_chars=300)

    user_block = f"Запрос пользователя:\n{q}"
    if has_attachments:
        types_hint = ", ".join(attachment_types or []) or "файл"
        user_block += f"\n[Прикреплены вложения: {types_hint}]"
    if history:
        user_block += f"\n\nКонтекст треда:\n{history}"

    messages = [
        {"role": "system", "text": _PERPLEXITY_ROUTER_SYSTEM},
        {"role": "user", "text": user_block},
    ]

    _fallback = LlmFlowDecision(
        flow="search_rag", needs_search=True, answer_model="pro",
        reason="perplexity_router_fallback",
    )

    try:
        raw = await llm.complete_text(messages, model="lite", max_tokens=128, temperature=0.0)
        m = _PERPLEXITY_ROUTER_JSON_RE.search(raw or "")
        if not m:
            return _fallback
        data = json.loads(m.group())
        flow_val = str(data.get("flow") or "perplexity").strip()
        reason = str(data.get("reason") or "perplexity_router")[:200]

        logger.warning(
            "PERPLEXITY_ROUTER raw=%s flow=%s",
            (raw or "")[:150], flow_val,
        )

        # Chat (вопросы о возможностях, написание текста) → ответ из знаний, без поиска
        if flow_val == "chat":
            return LlmFlowDecision(
                flow="search_rag", needs_search=False, answer_model="pro", reason=reason,
            )

        # Текстовые/поисковые запросы → Perplexity Agent API, effort low (needs_search=True)
        if flow_val == "perplexity" or flow_val not in (
            "chat", "image_generate", "image_edit", "image_compose",
            "export_chat_document",
            "compress_pdf", "convert_pdf", "compress_image",
            "image_to_pdf", "split_pdf", "create_reminder",
        ):
            return LlmFlowDecision(
                flow="search_rag", needs_search=True, answer_model="pro", reason=reason,
            )

        # Спецоперации — стандартные флоу
        _SPEC_FLOWS_NEEDS_SEARCH = frozenset({"export_chat_document"})
        return LlmFlowDecision(
            flow=flow_val,  # type: ignore[arg-type]
            needs_search=flow_val in _SPEC_FLOWS_NEEDS_SEARCH,
            answer_model="pro",
            reason=reason,
        )

    except Exception:
        logger.exception("perplexity router failed, using fallback")
        return _fallback

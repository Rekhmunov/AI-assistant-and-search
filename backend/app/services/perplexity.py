"""Perplexity Agent API — встроенный поиск + ответ (без Yandex Search)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from app.core.config import Settings, get_settings
from app.services.llm_prompted import PromptedLLMMixin
from app.services.attachment_bundle import VisionImage
from app.services.llm_provider import LLMProvider, SearchSource
from app.services.perplexity_effort import normalize_effort
from app.services.perplexity_sources import map_perplexity_sources
from app.services.prompts.defaults import ANSWER_DIRECT, ANSWER_META, FOLLOW_UPS_SYSTEM
from app.services.prompts.store import PromptStore
from app.services.search_query import is_meta_assistant_query
from app.services.yandex_errors import YandexServiceError
from app.services.yandex_gpt import (
    _query_has_document_block,
    _yield_text_paced,
)

logger = logging.getLogger(__name__)

AnswerModel = Literal["lite", "pro"]

PERPLEXITY_PROVIDER_ID = "perplexity"
# Текущие fast и low работают на этой модели. Прямой ответ без effort не получает web_search.
_DIRECT_MODEL = "openai/gpt-6-luna"
_MAX_SEARCH_SOURCES = 15

_CITATION_RULES = (
    "Цитируй источники нумерованными метками [1], [2] сразу после утверждения. "
    "Не используй метки вида [web:1] и не добавляй отдельный список литературы."
)

_SYSTEM_SEARCH = (
    "Ты — Glosix: умный ассистент с доступом к актуальному веб-поиску. "
    "Язык ответа: русский. Отвечай по сути, структурированно. "
    "Сохраняй ссылки на источники [1], [2] в тексте, если они есть в выдаче API.\n\n"
    "Возможности сервиса Glosix (отвечай точно по этому списку, не придумывай лишнего):\n"
    "- Поиск в интернете и ответы на любые вопросы\n"
    "- Генерация изображений по описанию (тариф Pro)\n"
    "- Редактирование и объединение изображений (тариф Pro)\n"
    "- Анализ прикреплённых фото через Vision (тариф Pro)\n"
    "- Работа с PDF: сжатие, конвертация в JPG, разбивка на страницы\n"
    "- Работа с изображениями: сжатие, конвертация в PDF\n"
    "- Генерация документов: договоры, заявления, инструкции\n"
    "- Агенты в MAX-мессенджере: постинг, напоминания, учёт затрат\n"
    "Когда пользователь спрашивает о возможностях — отвечай ТОЛЬКО по этому списку.\n\n"
    "Агенты сервиса (создаются на странице https://glosix.ru/agents):\n"
    "1. Агент напоминаний — отправляет напоминания в личку или группу по расписанию (раз в день, неделю, в конкретное время). Создать: https://glosix.ru/agents\n"
    "2. Агент постинга — автоматически генерирует и публикует посты в MAX-канал по расписанию. Создать: https://glosix.ru/agents\n"
    "3. Агент учёта затрат (секретарь) — записывает расходы из группового чата, формирует Excel-отчёты. Создать: https://glosix.ru/agents\n"
    "4. Личный ассистент — умный DM-помощник в MAX, отвечает на вопросы, ищет информацию. Создать: https://glosix.ru/agents\n"
    "Когда пользователь спрашивает 'можешь сделать напоминание', 'как настроить постинг', 'умеешь вести учёт' — "
    "объясни что это делается через соответствующего агента и дай ссылку https://glosix.ru/agents для создания.\n\n"
    + _CITATION_RULES
)

_WEB_CITE_RE = re.compile(r"\[(?:web|source):(\d+)\]", re.IGNORECASE)


def is_perplexity_provider(provider_id: str) -> bool:
    return provider_id == PERPLEXITY_PROVIDER_ID


def normalize_chat_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """После необязательных system user/assistant должны чередоваться."""
    normalized: list[dict[str, str]] = []
    for msg in messages:
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role not in ("system", "user", "assistant") or not content:
            continue
        if role == "system":
            normalized.append({"role": "system", "content": content})
            continue
        if normalized and normalized[-1]["role"] == role:
            merged = f"{normalized[-1]['content']}\n\n{content}"
            normalized[-1]["content"] = merged[:8000]
        else:
            normalized.append({"role": role, "content": content[:8000]})

    first_non_system = next(
        (i for i, msg in enumerate(normalized) if msg["role"] != "system"),
        len(normalized),
    )
    if first_non_system < len(normalized) and normalized[first_non_system]["role"] == "assistant":
        normalized.insert(first_non_system, {"role": "user", "content": "Продолжение диалога."})
    return normalized


def agent_input_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    """Диалог для поля input. Системный текст уходит в instructions."""
    items: list[dict[str, str]] = []
    for msg in normalize_chat_messages(messages):
        if msg["role"] == "system":
            continue
        items.append({"type": "message", "role": msg["role"], "content": msg["content"]})
    return items


def output_text_from_response(data: dict[str, Any]) -> str:
    direct = data.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    parts: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for block in item.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "output_text" and block.get("text"):
                parts.append(str(block["text"]))
    return "".join(parts)


def search_results_from_response(data: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for item in data.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "search_results":
            found.extend(r for r in (item.get("results") or []) if isinstance(r, dict))
    return found


def image_results_from_response(data: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for item in data.get("output") or []:
        if isinstance(item, dict) and item.get("type") == "image_search_results":
            found.extend(r for r in (item.get("results") or []) if isinstance(r, dict))
    return found


def order_search_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Несколько поисков делят одно пространство id — сортируем, чтобы [1] совпал с первым источником."""
    if results and all(isinstance(item.get("id"), int) for item in results):
        return sorted(results, key=lambda item: int(item["id"]))
    return results


class CitationRewriter:
    """[web:1] → [1]. Хвост незакрытой метки придерживаем до следующего куска."""

    def __init__(self) -> None:
        self._hold = ""

    def push(self, chunk: str) -> str:
        data = self._hold + (chunk or "")
        self._hold = ""
        cut = data.rfind("[")
        if cut != -1 and "]" not in data[cut:]:
            tail = data[cut:]
            if len(tail) <= 16 and _maybe_citation_prefix(tail):
                self._hold = tail
                data = data[:cut]
        return _WEB_CITE_RE.sub(r"[\1]", data)

    def flush(self) -> str:
        out = _WEB_CITE_RE.sub(r"[\1]", self._hold)
        self._hold = ""
        return out


def _maybe_citation_prefix(tail: str) -> bool:
    lowered = tail.lower()
    return (
        "[web:".startswith(lowered)
        or lowered.startswith("[web:")
        or "[source:".startswith(lowered)
        or lowered.startswith("[source:")
        or bool(re.fullmatch(r"\[\d*", tail))
    )


@dataclass
class PerplexitySearchEvent:
    text: str | None = None
    sources: list[SearchSource] | None = None
    related_questions: list[str] = field(default_factory=list)
    usage: dict[str, Any] | None = None
    model: str | None = None
    images: list[dict[str, Any]] = field(default_factory=list)  # [{image_url, origin_url, title, width, height}]


class PerplexityProvider(PromptedLLMMixin, LLMProvider):
    prompt_namespace = "perplexity"

    def __init__(self, settings: Settings | None = None, *, prompt_store: PromptStore | None = None):
        self.settings = settings or get_settings()
        self.prompts = prompt_store
        self._last_related_questions: list[str] = []

    @property
    def configured(self) -> bool:
        return self.settings.perplexity_configured

    def _model_name(self, model: AnswerModel) -> str:
        if model == "pro":
            return normalize_effort(self.settings.perplexity_model_pro, "low")
        return normalize_effort(self.settings.perplexity_model_lite, "fast")

    def _agent_url(self) -> str:
        return f"{self.settings.perplexity_base_url.rstrip('/')}/v1/agent"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.perplexity_api_key.strip()}",
            "Content-Type": "application/json",
        }

    def _http_client(self, *, timeout: float) -> httpx.AsyncClient:
        proxy = (self.settings.perplexity_http_proxy or "").strip() or None
        if proxy:
            return httpx.AsyncClient(timeout=timeout, proxy=proxy)
        return httpx.AsyncClient(timeout=timeout)

    def _history_messages(self, history: list[tuple[str, str]], *, max_turns: int = 6) -> list[dict[str, str]]:
        msgs: list[dict[str, str]] = []
        for role, text in history[-max_turns * 2 :]:
            r = "assistant" if role == "assistant" else "user"
            t = (text or "").strip()
            if t:
                msgs.append({"role": r, "content": t[:4000]})
        return normalize_chat_messages(msgs)

    def _build_user_turn(
        self,
        query: str,
        *,
        prior_sources_block: str = "",
        max_chars: int = 6000,
    ) -> str:
        parts: list[str] = []
        extra = prior_sources_block.strip()
        if extra:
            parts.append(extra[:3000])
        parts.append((query or "").strip()[:4000])
        return "\n\n".join(p for p in parts if p)[:max_chars]

    def _conversation(
        self,
        query: str,
        history: list[tuple[str, str]],
        *,
        prior_sources_block: str = "",
    ) -> list[dict[str, str]]:
        messages = self._history_messages(history)
        messages.append(
            {
                "role": "user",
                "content": self._build_user_turn(query, prior_sources_block=prior_sources_block),
            }
        )
        return agent_input_messages(messages)

    def _search_payload(self, query: str, history: list[tuple[str, str]], *, model: AnswerModel, prior_sources_block: str) -> dict[str, Any]:
        # instructions у effort заменяет его системный промпт, включая требование вызвать web_search.
        # Правила Glosix кладём в реплику пользователя и оставляем промпт уровня effort.
        items = self._conversation(query, history, prior_sources_block=prior_sources_block)
        prefix = _SYSTEM_SEARCH
        if model == "pro":
            prefix += (
                "\nЕсли вопрос про человека, место, предмет или событие, "
                "вызови image_search и не подменяй поиск картинок текстовым ответом."
            )
        if items and items[-1]["role"] == "user":
            items[-1]["content"] = f"{prefix}\n\n{items[-1]['content']}"[:8000]
        payload: dict[str, Any] = {
            "effort": self._model_name(model),
            "input": items,
            "stream": True,
            "language_preference": "ru",
            "max_output_tokens": 2800,
            "temperature": 0.2,
        }
        tools: list[dict[str, Any]] = []
        recency = (self.settings.perplexity_search_recency_filter or "").strip()
        if recency:
            tools.append({"type": "web_search", "filters": {"search_recency_filter": recency}})
        if model == "pro":
            tools.append({"type": "image_search", "max_results": 8})
        if tools:
            payload["tools"] = tools
        return payload

    def _direct_payload(
        self,
        *,
        model: AnswerModel,
        instructions: str,
        input_items: list[dict[str, Any]] | str,
        stream: bool,
        max_output_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        # Без effort и без tools модель не ищет. tool_choice=none не снимает инструменты уровня effort.
        return {
            "model": _DIRECT_MODEL,
            "instructions": instructions,
            "input": input_items,
            "stream": stream,
            "language_preference": "ru",
            "max_output_tokens": max_output_tokens,
            "temperature": temperature,
        }

    async def stream_search_answer(
        self,
        query: str,
        history: list[tuple[str, str]],
        *,
        model: AnswerModel = "lite",
        prior_sources_block: str = "",
    ) -> AsyncIterator[PerplexitySearchEvent]:
        """Agent API: поиск + ответ. Источники из search_results."""
        if not self.configured:
            mock_sources = [
                SearchSource(
                    index=1,
                    url="https://example.com",
                    title="Mock Perplexity",
                    snippet="Задайте PERPLEXITY_API_KEY",
                    domain="example.com",
                )
            ]
            yield PerplexitySearchEvent(sources=mock_sources)
            async for part in _yield_text_paced("Ответ в режиме mock (PERPLEXITY_API_KEY не задан). [1]"):
                yield PerplexitySearchEvent(text=part)
            return

        effort = self._model_name(model)
        payload = self._search_payload(
            query, history, model=model, prior_sources_block=prior_sources_block
        )
        timeout = 180.0 if model == "pro" else 120.0

        raw_results: list[dict[str, Any]] = []
        images: list[dict[str, Any]] = []
        usage: dict[str, Any] | None = None
        model_id = effort
        sources_sent_count = 0
        emitted_text = False
        rewriter = CitationRewriter()

        def _sources() -> list[SearchSource]:
            return map_perplexity_sources(
                search_results=order_search_results(raw_results),
                max_sources=_MAX_SEARCH_SOURCES,
            )

        try:
            async with self._http_client(timeout=timeout) as client:
                async with client.stream(
                    "POST",
                    self._agent_url(),
                    headers=self._headers(),
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", errors="replace")[:500]
                        raise YandexServiceError(
                            "perplexity",
                            f"Perplexity недоступен (HTTP {response.status_code}): {body}",
                            response.status_code,
                        )
                    async for line in response.aiter_lines():
                        event = _parse_sse_data(line)
                        if event is None:
                            continue
                        kind = str(event.get("type") or "")
                        if kind in ("response.failed", "response.cancelled", "error"):
                            raise YandexServiceError("perplexity", _stream_error_message(event))

                        if kind == "response.reasoning.search_results":
                            _merge_search_results(raw_results, event.get("results"))
                        elif kind == "response.reasoning.image_search_results":
                            _merge_images(images, event.get("results"))
                        elif kind == "response.output_item.done":
                            item = event.get("item") if isinstance(event.get("item"), dict) else {}
                            if item.get("type") == "search_results":
                                _merge_search_results(raw_results, item.get("results"))
                            elif item.get("type") == "image_search_results":
                                _merge_images(images, item.get("results"))

                        if kind in ("response.completed", "response.incomplete"):
                            resp = event.get("response") if isinstance(event.get("response"), dict) else {}
                            if resp.get("model"):
                                model_id = str(resp["model"])
                            if isinstance(resp.get("usage"), dict):
                                usage = resp["usage"]
                            _merge_search_results(raw_results, search_results_from_response(resp))
                            _merge_images(images, image_results_from_response(resp))
                        sources = _sources()
                        if sources and len(sources) > sources_sent_count:
                            sources_sent_count = len(sources)
                            yield PerplexitySearchEvent(sources=sources, model=model_id)

                        if kind in ("response.completed", "response.incomplete") and not emitted_text:
                            resp = event.get("response") if isinstance(event.get("response"), dict) else {}
                            leftover = output_text_from_response(resp)
                            if leftover:
                                text = rewriter.push(leftover) + rewriter.flush()
                                if text:
                                    emitted_text = True
                                    yield PerplexitySearchEvent(text=text, model=model_id)

                        if kind == "response.output_text.delta":
                            piece = rewriter.push(str(event.get("delta") or ""))
                            if piece:
                                emitted_text = True
                                yield PerplexitySearchEvent(text=piece, model=model_id)

            tail = rewriter.flush()
            if tail:
                yield PerplexitySearchEvent(text=tail, model=model_id)
        except httpx.HTTPError as e:
            logger.exception("Perplexity stream failed")
            raise YandexServiceError("perplexity", "Perplexity недоступен (сеть)") from e

        self._last_related_questions = []
        sources = _sources()
        if sources and len(sources) > sources_sent_count:
            yield PerplexitySearchEvent(sources=sources, model=model_id)
        if usage or images:
            yield PerplexitySearchEvent(usage=usage, images=images, model=model_id)

    async def stream_answer(
        self,
        query: str,
        sources: list[SearchSource],
        history: list[tuple[str, str]],
        model: AnswerModel = "lite",
        prior_sources_block: str = "",
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        async for event in self.stream_search_answer(
            query,
            history,
            model=model,
            prior_sources_block=prior_sources_block,
        ):
            if event.text:
                yield event.text

    async def stream_answer_direct(
        self,
        query: str,
        history: list[tuple[str, str]],
        model: AnswerModel = "lite",
        prior_sources_block: str = "",
    ) -> AsyncIterator[str]:
        if not self.configured:
            async for part in _yield_text_paced("Ответ по контексту (mock Perplexity)."):
                yield part
            return

        if _query_has_document_block(query):
            system = await self.get_prompt("answer_document", ANSWER_DIRECT)
        elif is_meta_assistant_query(query):
            system = await self.get_prompt("answer_meta", ANSWER_META)
        else:
            system = await self.get_prompt("answer_direct", ANSWER_DIRECT)

        payload = self._direct_payload(
            model=model,
            instructions=system,
            input_items=self._conversation(query, history, prior_sources_block=prior_sources_block),
            stream=True,
            max_output_tokens=2000,
            temperature=0.35,
        )
        async for piece in self._stream_direct_payload(payload):
            yield piece

    def _vision_input(
        self,
        query: str,
        vision_images: list[VisionImage],
        history: list[tuple[str, str]],
        *,
        prior_sources_block: str = "",
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = list(
            self._conversation(query, history, prior_sources_block=prior_sources_block)
        )
        if not items:
            items.append({"type": "message", "role": "user", "content": (query or "Опиши изображение.")[:4000]})
        text = items[-1].get("content")
        if not isinstance(text, str):
            text = query or "Опиши изображение."
        parts: list[dict[str, str]] = [{"type": "input_text", "text": text}]
        for image in vision_images[:8]:
            image_url = _perplexity_image_data_url(image)
            if image_url:
                parts.append({"type": "input_image", "image_url": image_url})
        items[-1] = {"type": "message", "role": "user", "content": parts}
        return items

    async def summarize_vision_for_search(
        self,
        query: str,
        vision_images: list[VisionImage],
        history: list[tuple[str, str]],
        *,
        prior_sources_block: str = "",
    ) -> str:
        if not self.configured:
            return "Mock: на фото объект для поиска."
        payload = self._direct_payload(
            model="lite",
            instructions=(
                "Ты помощник Glosix. По фото подготовь данные для веб-поиска. "
                "Кратко, по-русски: что на изображении и что имеет смысл искать. "
                "Не выдумывай то, чего не видно."
            ),
            input_items=self._vision_input(
                query, vision_images, history, prior_sources_block=prior_sources_block
            ),
            stream=False,
            max_output_tokens=900,
            temperature=0.2,
        )
        try:
            async with self._http_client(timeout=90.0) as client:
                resp = await client.post(self._agent_url(), headers=self._headers(), json=payload)
                if resp.status_code >= 400:
                    raise YandexServiceError(
                        "perplexity",
                        f"Perplexity vision HTTP {resp.status_code}: {(resp.text or '')[:300]}",
                        resp.status_code,
                    )
                return output_text_from_response(resp.json())
        except httpx.HTTPError as e:
            raise YandexServiceError("perplexity", "Perplexity недоступен (сеть)") from e

    async def stream_answer_vision(
        self,
        query: str,
        vision_images: list[VisionImage],
        history: list[tuple[str, str]],
        model: AnswerModel = "pro",
        prior_sources_block: str = "",
    ) -> AsyncIterator[str]:
        if not self.configured:
            async for part in _yield_text_paced("Ответ по фото (mock Perplexity)."):
                yield part
            return
        system = await self.get_prompt("answer_vision", ANSWER_DIRECT)
        payload = self._direct_payload(
            model=model,
            instructions=system,
            input_items=self._vision_input(
                query, vision_images, history, prior_sources_block=prior_sources_block
            ),
            stream=True,
            max_output_tokens=2000,
            temperature=0.3,
        )
        async for piece in self._stream_direct_payload(payload):
            yield piece

    async def _stream_direct_payload(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        rewriter = CitationRewriter()
        emitted = False
        try:
            async with self._http_client(timeout=90.0) as client:
                async with client.stream(
                    "POST",
                    self._agent_url(),
                    headers=self._headers(),
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", errors="replace")[:400]
                        raise YandexServiceError(
                            "perplexity",
                            f"Perplexity direct HTTP {response.status_code}: {body}",
                            response.status_code,
                        )
                    async for line in response.aiter_lines():
                        event = _parse_sse_data(line)
                        if event is None:
                            continue
                        kind = str(event.get("type") or "")
                        if kind in ("response.failed", "response.cancelled", "error"):
                            raise YandexServiceError("perplexity", _stream_error_message(event))
                        if kind == "response.output_text.delta":
                            piece = rewriter.push(str(event.get("delta") or ""))
                            if piece:
                                emitted = True
                                yield piece
                        elif kind in ("response.completed", "response.incomplete") and not emitted:
                            resp = event.get("response") if isinstance(event.get("response"), dict) else {}
                            leftover = output_text_from_response(resp)
                            if leftover:
                                text = rewriter.push(leftover) + rewriter.flush()
                                if text:
                                    emitted = True
                                    yield text
            tail = rewriter.flush()
            if tail:
                yield tail
        except httpx.HTTPError as e:
            raise YandexServiceError("perplexity", "Perplexity недоступен (сеть)") from e

    async def generate_follow_ups(self, query: str, answer: str) -> list[str]:
        from app.services.yandex_gpt import _default_follow_up_suggestions

        if not self.configured:
            return _default_follow_up_suggestions(query)

        system = await self.get_prompt("follow_ups_system", FOLLOW_UPS_SYSTEM)
        payload = self._direct_payload(
            model="lite",
            instructions=system,
            input_items=f"Вопрос: {query[:500]}\n\nОтвет:\n{answer[:2000]}",
            stream=False,
            max_output_tokens=200,
            temperature=0.4,
        )
        try:
            async with self._http_client(timeout=45.0) as client:
                resp = await client.post(self._agent_url(), headers=self._headers(), json=payload)
                resp.raise_for_status()
                text = output_text_from_response(resp.json())
                if not text:
                    return _default_follow_up_suggestions(query)
                lines = [ln.strip(" •-\t") for ln in text.splitlines() if ln.strip()]
                return [ln for ln in lines if len(ln) > 3][:3] or _default_follow_up_suggestions(query)
        except Exception:
            logger.exception("Perplexity follow-ups failed")
            return _default_follow_up_suggestions(query)


def _parse_sse_data(line: str) -> dict[str, Any] | None:
    if not line.startswith("data:"):
        return None
    raw = line[5:].strip()
    if not raw or raw == "[DONE]":
        return None
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return event if isinstance(event, dict) else None


def _stream_error_message(event: dict[str, Any]) -> str:
    err = event.get("error") if isinstance(event.get("error"), dict) else event
    message = str(err.get("message") or err.get("code") or "ошибка потока")
    return f"Perplexity недоступен: {message[:300]}"


_PERPLEXITY_IMAGE_MIMES = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG": "image/png",
    b"GIF8": "image/gif",
}


def _perplexity_image_data_url(image: VisionImage) -> str:
    """Perplexity принимает JPEG, PNG, WEBP и GIF. HEIC и чужой MIME переводим в JPEG."""
    import base64

    raw_b64 = (image.data_base64 or "").strip()
    if raw_b64.startswith("data:") and "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    if not raw_b64:
        return ""
    try:
        data = base64.standard_b64decode(raw_b64)
    except Exception:
        return ""
    mime = ""
    for magic, detected in _PERPLEXITY_IMAGE_MIMES.items():
        if data.startswith(magic):
            mime = detected
            break
    if not mime and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mime = "image/webp"
    if not mime:
        from app.services.attachment_bundle import convert_image_to_jpeg

        converted = convert_image_to_jpeg(data)
        if converted == data:
            return ""
        data = converted
        mime = "image/jpeg"
    encoded = base64.standard_b64encode(data).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _merge_search_results(target: list[dict[str, Any]], results: Any) -> None:
    seen = {
        (item.get("id"), str(item.get("url") or "").strip().lower())
        for item in target
    }
    if not isinstance(results, list):
        return
    for item in results:
        if not isinstance(item, dict):
            continue
        key = (item.get("id"), str(item.get("url") or "").strip().lower())
        if not key[1] or key in seen:
            continue
        seen.add(key)
        target.append(item)


def _merge_images(target: list[dict[str, Any]], results: Any) -> None:
    seen = {str(img.get("image_url") or "") for img in target}
    if not isinstance(results, list):
        return
    for img in results:
        if not isinstance(img, dict):
            continue
        url = str(img.get("image_url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        target.append(img)

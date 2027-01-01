"""Alice AI LLM Flash через OpenAI-совместимый API Yandex AI Studio."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator

import httpx

from app.services.facts.models import FactPack
from app.services.llm_provider import SearchSource
from app.services.prompts.defaults import FOLLOW_UPS_SYSTEM
from app.services.yandex_errors import YandexServiceError
from app.services.yandex_gpt import (
    AnswerModel,
    YandexGPTProvider,
    _default_follow_up_suggestions,
    _finalize_follow_up_suggestions,
    _yield_text_paced,
)

logger = logging.getLogger(__name__)


def _to_openai_messages(messages: list[dict]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for message in messages:
        role = message.get("role")
        text = str(message.get("text") or message.get("content") or "").strip()
        if role in ("system", "user", "assistant") and text:
            out.append({"role": str(role), "content": text})
    return out


def _text_from_chat_json(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts).strip()
    return ""


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts)
    return ""


def _delta_text(event: dict) -> str:
    choices = event.get("choices") or []
    if not choices:
        return ""
    delta = choices[0].get("delta") or {}
    text = _content_text(delta.get("content"))
    if text:
        return text
    message = choices[0].get("message") or {}
    return _content_text(message.get("content"))


def _stream_piece(text: str, accumulated: str) -> tuple[str, str]:
    """Yandex обычно шлёт дельту. Если пришёл уже накопленный текст, берём только хвост."""
    if not text:
        return "", accumulated
    if accumulated and text.startswith(accumulated) and len(text) > len(accumulated):
        return text[len(accumulated):], text
    return text, accumulated + text


class AliceFlashProvider(YandexGPTProvider):
    """Та же сборка промптов, что у Yandex GPT, вызов через chat/completions."""

    def _model_uri(self, model: AnswerModel = "lite") -> str:
        del model
        return self.settings.alice_flash_model_uri()

    def _chat_url(self) -> str:
        base = (self.settings.yandex_ai_studio_base_url or "https://ai.api.cloud.yandex.net/v1").rstrip("/")
        return f"{base}/chat/completions"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Api-Key {self.settings.yandex_api_key}",
            "Content-Type": "application/json",
        }
        folder = (self.settings.yandex_folder_id or "").strip()
        if folder:
            # OpenAI-совместимый API AI Studio берёт каталог из OpenAI-Project.
            headers["OpenAI-Project"] = folder
            headers["x-folder-id"] = folder
        return headers

    def _http_error(self, status_code: int, body: str) -> YandexServiceError:
        detail = body.replace("\n", " ").strip()[:240]
        message = f"Alice AI LLM Flash недоступна (HTTP {status_code})"
        if detail:
            message += f": {detail}"
        return YandexServiceError("gpt", message, status_code)

    async def complete_text(
        self,
        messages: list[dict],
        model: AnswerModel = "lite",
        max_tokens: int = 300,
        temperature: float = 0.2,
    ) -> str:
        if not self.settings.yandex_configured:
            return '{"needs_search": true, "search_query": "mock", "answer_model": "lite", "reason": "mock"}'

        from app.services.usage_billing import charge_account_request

        await charge_account_request()
        payload = {
            "model": self._model_uri(model),
            "messages": _to_openai_messages(messages),
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(self._chat_url(), headers=self._headers(), json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as e:
            logger.error("Alice Flash HTTP %s: %s", e.response.status_code, e.response.text[:500])
            raise self._http_error(e.response.status_code, e.response.text) from e
        except httpx.HTTPError as e:
            logger.exception("Alice Flash request failed")
            raise YandexServiceError("gpt", "Alice AI LLM Flash недоступна (сеть)") from e
        return _text_from_chat_json(data)

    async def _stream_chat(
        self,
        messages: list[dict],
        *,
        model: AnswerModel,
        max_tokens: int,
        temperature: float,
    ) -> AsyncIterator[str]:
        from app.services.usage_billing import charge_account_request

        await charge_account_request()
        payload = {
            "model": self._model_uri(model),
            "messages": _to_openai_messages(messages),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        yielded = False
        accumulated = ""
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST", self._chat_url(), headers=self._headers(), json=payload
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread()).decode("utf-8", errors="replace")
                        logger.error("Alice Flash stream HTTP %s: %s", response.status_code, body[:500])
                        raise self._http_error(response.status_code, body)
                    async for line in response.aiter_lines():
                        raw = line.strip()
                        if not raw or raw == "[DONE]":
                            continue
                        if raw.startswith("data:"):
                            raw = raw[5:].strip()
                        if not raw or raw == "[DONE]" or not raw.startswith("{"):
                            continue
                        try:
                            event = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        piece, accumulated = _stream_piece(_delta_text(event), accumulated)
                        if piece:
                            yielded = True
                            yield piece
        except YandexServiceError:
            raise
        except httpx.HTTPError as e:
            logger.exception("Alice Flash stream failed")
            raise YandexServiceError("gpt", "Alice AI LLM Flash недоступна (сеть)") from e

        if yielded:
            return

        logger.info("Alice Flash stream returned no text, using non-streaming fallback")
        text = await self.complete_text(messages, model=model, max_tokens=max_tokens, temperature=temperature)
        if not text:
            logger.warning("Alice Flash fallback returned empty text")
            return
        async for part in _yield_text_paced(text):
            yield part

    async def stream_answer(
        self,
        query: str,
        sources: list[SearchSource],
        history: list[tuple[str, str]],
        model: AnswerModel = "lite",
        prior_sources_block: str = "",
        *,
        hint_clarify: str | None = None,
        strict_facts: bool = False,
        fact_pack: FactPack | None = None,
        intent_howto: bool = False,
        grounding_mode: str = "strict",
    ) -> AsyncIterator[str]:
        if not self.settings.yandex_configured:
            mock = (
                "Квантовые компьютеры используют кубиты и суперпозицию [1][2]. "
                "Они перспективны для отдельных задач [2]."
            )
            for word in mock.split(" "):
                yield word + " "
            return

        messages = await self._build_messages_search(
            query,
            sources,
            history,
            prior_sources_block,
            hint_clarify=hint_clarify,
            strict_facts=strict_facts,
            fact_pack=fact_pack,
            intent_howto=intent_howto,
            grounding_mode=grounding_mode,
        )
        async for chunk in self._stream_chat(
            messages,
            model=model,
            max_tokens=4500 if model == "pro" else 2800,
            temperature=0.35 if model == "pro" else 0.3,
        ):
            yield chunk

    async def stream_answer_direct(
        self,
        query: str,
        history: list[tuple[str, str]],
        model: AnswerModel = "lite",
        prior_sources_block: str = "",
    ) -> AsyncIterator[str]:
        if not self.settings.yandex_configured:
            for word in "Отвечаю по контексту диалога без нового поиска.".split(" "):
                yield word + " "
            return

        messages = await self._build_messages_direct(query, history, prior_sources_block)
        async for chunk in self._stream_chat(
            messages,
            model=model,
            max_tokens=2500 if model == "pro" else 1500,
            temperature=0.4,
        ):
            yield chunk

    async def generate_follow_ups(self, query: str, answer: str) -> list[str]:
        if not self.settings.yandex_configured:
            return _default_follow_up_suggestions(query)

        follow_system = await self.get_prompt("follow_ups_system", FOLLOW_UPS_SYSTEM)
        messages = [
            {"role": "system", "text": follow_system},
            {"role": "user", "text": f"Запрос: {query}\n\nОтвет: {answer[:2000]}"},
        ]
        try:
            text = await self.complete_text(messages, model="lite", max_tokens=320, temperature=0.4)
        except Exception:
            logger.exception("Alice Flash follow-ups failed")
            return _default_follow_up_suggestions(query)

        match = re.search(r"\[.*\]", text, re.DOTALL)
        if match:
            try:
                items = json.loads(match.group())
                if isinstance(items, list):
                    return _finalize_follow_up_suggestions([str(x) for x in items], query)
            except json.JSONDecodeError:
                pass
        lines = [q.strip() for q in text.split("\n") if q.strip()]
        if lines:
            return _finalize_follow_up_suggestions(lines, query)
        return _default_follow_up_suggestions(query)

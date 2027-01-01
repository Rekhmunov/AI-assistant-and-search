"""Реестр LLM и поисковых провайдеров (расширяемый список для админки)."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    label: str
    kind: str  # llm | search
    configured: bool
    hint: str | None = None


def list_llm_providers(settings: Settings) -> list[ProviderInfo]:
    yandex_ok = settings.yandex_configured
    deepseek_ok = settings.deepseek_configured
    return [
        ProviderInfo(
            id="alice_flash",
            label="Alice AI LLM Flash",
            kind="llm",
            configured=yandex_ok,
            hint=None if yandex_ok else "Нужны YANDEX_FOLDER_ID и YANDEX_API_KEY в .env",
        ),
        ProviderInfo(
            id="deepseek",
            label="DeepSeek Flash",
            kind="llm",
            configured=deepseek_ok,
            hint=(
                "Тот же пайплайн Glosix: Yandex Search + RAG; меняется только LLM."
                if deepseek_ok
                else "Нужен DEEPSEEK_API_KEY в .env"
            ),
        ),
    ]


def list_search_providers(settings: Settings) -> list[ProviderInfo]:
    yandex_ok = settings.yandex_configured
    return [
        ProviderInfo(
            id="yandex_search",
            label="Yandex Search",
            kind="search",
            configured=yandex_ok,
            hint=None if yandex_ok else "Нужны YANDEX_FOLDER_ID и YANDEX_API_KEY в .env",
        ),
    ]


VALID_LLM_IDS = frozenset({"alice_flash", "deepseek"})
VALID_FREE_LLM_IDS = frozenset({"deepseek"})
# Агентам нужен complete_text — Perplexity его не поддерживает
VALID_AGENT_LLM_IDS = frozenset({"alice_flash", "deepseek"})
VALID_SEARCH_IDS = frozenset({"yandex_search"})
VALID_VISION_IDS = frozenset({"deepseek"})
VALID_IMAGE_GEN_IDS = frozenset()
DEFAULT_IMAGE_GEN_PROVIDER = ""


def list_image_gen_providers(settings: Settings) -> list[ProviderInfo]:
    return []


def list_agent_llm_providers(settings: Settings) -> list[ProviderInfo]:
    """Провайдеры для агентов: все LLM с complete_text (без Perplexity)."""
    all_llm = {p.id: p for p in list_llm_providers(settings)}
    out: list[ProviderInfo] = []
    for pid in ("deepseek", "alice_flash"):
        p = all_llm.get(pid)
        if p:
            out.append(
                ProviderInfo(
                    id=p.id,
                    label=p.label,
                    kind="llm",
                    configured=p.configured,
                    hint="Используется для оркестрации агентов (complete_text). Perplexity недоступен.",
                )
            )
    return out


def list_free_llm_providers(settings: Settings) -> list[ProviderInfo]:
    """Провайдеры для Free-аккаунтов: только DeepSeek (lite в коде)."""
    all_llm = {p.id: p for p in list_llm_providers(settings)}
    out: list[ProviderInfo] = []
    for pid in ("deepseek",):
        p = all_llm.get(pid)
        if p:
            out.append(
                ProviderInfo(
                    id=p.id,
                    label=p.label,
                    kind="llm",
                    configured=p.configured,
                    hint="Free: только lite-модель и лимит free_searches_per_day",
                )
            )
    return out


def list_vision_providers(settings: Settings) -> list[ProviderInfo]:
    return []

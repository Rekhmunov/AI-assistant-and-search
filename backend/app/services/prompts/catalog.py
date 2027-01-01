"""Каталог промптов для админки и валидации ключей настроек."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.prompts.defaults import PROMPT_DEFAULTS


@dataclass(frozen=True)
class PromptDefinition:
    id: str
    label: str
    group: str
    provider: str
    description: str = ""
    rows: int = 8

    @property
    def setting_key(self) -> str:
        return f"prompt_{self.id}"

    @property
    def default(self) -> str:
        return PROMPT_DEFAULTS[self.id]


PROMPT_CATALOG: tuple[PromptDefinition, ...] = (
    PromptDefinition(
        id="yandex_gpt_answer_search",
        label="Ответ с поиском (system)",
        group="Ответ пользователю",
        provider="yandex_gpt",
        description="Основной system-промпт при ответе по источникам [1], [2].",
        rows=14,
    ),
    PromptDefinition(
        id="yandex_gpt_answer_meta",
        label="Ответ «кто ты / что умеешь» (system)",
        group="Ответ пользователю",
        provider="yandex_gpt",
        rows=6,
    ),
    PromptDefinition(
        id="yandex_gpt_answer_direct",
        label="Ответ без поиска (system)",
        group="Ответ пользователю",
        provider="yandex_gpt",
        rows=5,
    ),
    PromptDefinition(
        id="yandex_gpt_answer_document",
        label="Ответ с документом (system)",
        group="Ответ пользователю",
        provider="yandex_gpt",
        rows=8,
    ),
    PromptDefinition(
        id="yandex_gpt_answer_vision",
        label="Ответ по фото (vision, Claude)",
        group="Ответ пользователю",
        provider="yandex_gpt",
        description="Мультимодальный ответ по изображениям (используется через Claude API).",
        rows=10,
    ),
    PromptDefinition(
        id="yandex_gpt_rewriter_system",
        label="Rewriter перед поиском (system)",
        group="Пайплайн поиска",
        provider="yandex_gpt",
        description="Формирует search_queries и fact_slots до вызова Yandex Search.",
        rows=2,
    ),
    PromptDefinition(
        id="yandex_gpt_rewriter_user",
        label="Rewriter перед поиском (user-шаблон)",
        group="Пайплайн поиска",
        provider="yandex_gpt",
        description="Плейсхолдеры: {query}, {history_text}, {continuation_label}.",
        rows=16,
    ),
    PromptDefinition(
        id="yandex_gpt_extract_system",
        label="Извлечение фактов (system)",
        group="Пайплайн поиска",
        provider="yandex_gpt",
        rows=3,
    ),
    PromptDefinition(
        id="yandex_gpt_extract_user",
        label="Извлечение фактов (user-шаблон)",
        group="Пайплайн поиска",
        provider="yandex_gpt",
        description="Плейсхолдеры: {query}, {prefilled}, {sources_block}.",
        rows=12,
    ),
    PromptDefinition(
        id="yandex_gpt_extract_course_addon",
        label="Извлечение: доп. блок «курс/программа»",
        group="Пайплайн поиска",
        provider="yandex_gpt",
        rows=8,
    ),
    PromptDefinition(
        id="yandex_gpt_extract_financial_addon",
        label="Извлечение: доп. блок «финансы»",
        group="Пайплайн поиска",
        provider="yandex_gpt",
        rows=6,
    ),
    PromptDefinition(
        id="yandex_gpt_follow_ups_system",
        label="Подсказки «продолжить тему» (system)",
        group="Прочее",
        provider="yandex_gpt",
        rows=5,
    ),
)

_ANTHROPIC_PROMPTS: tuple[PromptDefinition, ...] = tuple(
    PromptDefinition(
        id=p.id.replace("yandex_gpt_", "anthropic_claude_", 1),
        label=p.label,
        group=p.group,
        provider="anthropic_claude",
        description=p.description,
        rows=p.rows,
    )
    for p in PROMPT_CATALOG
    if p.provider == "yandex_gpt"
)

PROMPT_CATALOG = PROMPT_CATALOG + _ANTHROPIC_PROMPTS

_DEEPSEEK_PROMPTS: tuple[PromptDefinition, ...] = tuple(
    PromptDefinition(
        id=p.id.replace("yandex_gpt_", "deepseek_", 1),
        label=p.label,
        group=p.group,
        provider="deepseek",
        description=p.description,
        rows=p.rows,
    )
    for p in PROMPT_CATALOG
    if p.provider == "yandex_gpt"
)

PROMPT_CATALOG = PROMPT_CATALOG + _DEEPSEEK_PROMPTS
PROMPT_CATALOG = tuple(
    PromptDefinition(
        id=p.id,
        label="Ответ по фото",
        group=p.group,
        provider=p.provider,
        description="Ответ DeepSeek Flash по прикреплённому фото.",
        rows=p.rows,
    )
    if p.id == "deepseek_answer_vision"
    else p
    for p in PROMPT_CATALOG
) + (
    PromptDefinition(
        id="deepseek_vision_search",
        label="Описание фото перед поиском (system)",
        group="Пайплайн поиска",
        provider="deepseek",
        rows=4,
    ),
)

_GIGACHAT_PROMPTS: tuple[PromptDefinition, ...] = tuple(
    PromptDefinition(
        id=p.id.replace("yandex_gpt_", "gigachat_", 1),
        label=p.label,
        group=p.group,
        provider="gigachat",
        description=p.description,
        rows=p.rows,
    )
    for p in PROMPT_CATALOG
    if p.provider == "yandex_gpt"
)

PROMPT_CATALOG = PROMPT_CATALOG + _GIGACHAT_PROMPTS

_PERPLEXITY_PROMPTS: tuple[PromptDefinition, ...] = (
    PromptDefinition(
        id="perplexity_answer_search",
        label="Ответ с поиском",
        group="Ответ пользователю",
        provider="perplexity",
        description="Правила Glosix для ответа Perplexity с веб-поиском. Текст добавляется к сообщению пользователя.",
        rows=14,
    ),
    PromptDefinition(
        id="perplexity_answer_direct",
        label="Ответ без поиска (system)",
        group="Ответ пользователю",
        provider="perplexity",
        rows=8,
    ),
    PromptDefinition(
        id="perplexity_answer_meta",
        label="Ответ «кто ты / что умеешь» (system)",
        group="Ответ пользователю",
        provider="perplexity",
        rows=6,
    ),
    PromptDefinition(
        id="perplexity_answer_document",
        label="Ответ с документом (system)",
        group="Ответ пользователю",
        provider="perplexity",
        rows=8,
    ),
    PromptDefinition(
        id="perplexity_answer_vision",
        label="Ответ по фото (system)",
        group="Ответ пользователю",
        provider="perplexity",
        rows=8,
    ),
    PromptDefinition(
        id="perplexity_vision_search",
        label="Описание фото перед поиском (system)",
        group="Пайплайн поиска",
        provider="perplexity",
        rows=4,
    ),
    PromptDefinition(
        id="perplexity_follow_ups_system",
        label="Подсказки «продолжить тему» (system)",
        group="Прочее",
        provider="perplexity",
        rows=5,
    ),
)

PROMPT_CATALOG = PROMPT_CATALOG + _PERPLEXITY_PROMPTS

# Промпты ответа остаются на ключах yandex_gpt_*, в админке они относятся к Alice Flash.
PROMPT_CATALOG = tuple(
    PromptDefinition(
        id=p.id,
        label=p.label,
        group=p.group,
        provider="alice_flash",
        description=p.description,
        rows=p.rows,
    )
    if p.provider == "yandex_gpt"
    else p
    for p in PROMPT_CATALOG
)

_by_provider: dict[str, list[PromptDefinition]] = {}
for _p in PROMPT_CATALOG:
    _by_provider.setdefault(_p.provider, []).append(_p)
PROMPTS_BY_PROVIDER: dict[str, tuple[PromptDefinition, ...]] = {
    k: tuple(v) for k, v in _by_provider.items()
}

PROMPT_SETTING_KEYS: frozenset[str] = frozenset(p.setting_key for p in PROMPT_CATALOG)

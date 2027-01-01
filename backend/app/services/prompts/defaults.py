"""Дефолтные промпты (источник правды; админка может переопределить в app_settings)."""

from __future__ import annotations

from app.services.prompts.yandex_answer_core import (
    ANSWER_DIRECT,
    ANSWER_DOCUMENT,
    ANSWER_META,
    ANSWER_SEARCH,
    ANSWER_VISION,
)

REWRITER_SYSTEM = "Ты планируешь поиск Glosix. Отвечай только JSON."

REWRITER_USER = """Составь поисковые запросы по вопросу пользователя.

Вопрос:
{query}

История:
{history_text}

Продолжение диалога: {continuation_label}

Поля:
- topic_type: general | place | product_tech | numeric | program
- intent: factual_current | howto | compare_analyze | document | edit_prior | chitchat
- fact_slots: fx_rate только для курса валют, weather_now, company_financial, course_program для обучения, похудения или тренировок. Иначе [].
- search_queries: 1–3 самодостаточных запроса для Yandex Search. Короткая реплика вроде «а завтра?» должна стать полным запросом из истории.
- needs_second_search: true, если нужны разные стороны темы.
- prefer_official_docs: true только для IT-сервиса, API или настройки.
- needs_clarification: true только если без города, даты или компании факт нельзя найти. Город сам не подставляй.
- grounding: strict для курса, погоды и финансов компании; synthesis для плана или how-to; иначе hybrid.

Ответь только JSON:
{{"topic_type":"general","intent":"factual_current","fact_slots":[],"grounding":"hybrid","search_queries":["..."],"needs_second_search":false,"prefer_official_docs":false,"needs_clarification":false,"clarification_question":null,"reason":"..."}}"""

EXTRACT_SYSTEM = "Извлеки факты из источников. Отвечай только JSON."

EXTRACT_USER = """Вопрос:
{query}

Уже известные факты, не повторяй их:
{prefilled}

Источники:
{sources_block}

Верни JSON:
{{"facts":[{{"id":"f1","claim":"краткое утверждение","source_index":1,"quote":"фрагмент источника","confidence":"high"}}],"gaps":[]}}

Бери только то, что есть в источниках. claim пиши по-русски. Если данных нет, facts оставь пустым. Не больше 12 фактов, для плана — до 20."""

EXTRACT_COURSE_ADDON = """
Это план обучения, питания или тренировок, не курс валют. Выпиши пункты плана из источников. Числа бери только из цитаты. До 20 фактов."""

EXTRACT_FINANCIAL_ADDON = """
Для оборота, выручки или прибыли укажи год и валюту. Если в источнике есть число, добавь его в facts."""

FOLLOW_UPS_SYSTEM = (
    "Верни JSON-массив из трёх коротких фраз для продолжения темы. "
    "Без знака вопроса, 4–12 слов."
)

_YANDEX_PROMPT_DEFAULTS: dict[str, str] = {
    "yandex_gpt_answer_search": ANSWER_SEARCH,
    "yandex_gpt_answer_meta": ANSWER_META,
    "yandex_gpt_answer_direct": ANSWER_DIRECT,
    "yandex_gpt_answer_document": ANSWER_DOCUMENT,
    "yandex_gpt_answer_vision": ANSWER_VISION,
    "yandex_gpt_rewriter_system": REWRITER_SYSTEM,
    "yandex_gpt_rewriter_user": REWRITER_USER,
    "yandex_gpt_extract_system": EXTRACT_SYSTEM,
    "yandex_gpt_extract_user": EXTRACT_USER,
    "yandex_gpt_extract_course_addon": EXTRACT_COURSE_ADDON,
    "yandex_gpt_extract_financial_addon": EXTRACT_FINANCIAL_ADDON,
    "yandex_gpt_follow_ups_system": FOLLOW_UPS_SYSTEM,
}

from app.services.prompts.provider_answer_defaults import PROVIDER_ANSWER_PROMPTS

PROMPT_DEFAULTS: dict[str, str] = dict(_YANDEX_PROMPT_DEFAULTS)
for _key, _val in _YANDEX_PROMPT_DEFAULTS.items():
    for _provider_id, _answer_overrides in PROVIDER_ANSWER_PROMPTS.items():
        _pkey = _key.replace("yandex_gpt_", f"{_provider_id}_", 1)
        PROMPT_DEFAULTS[_pkey] = _answer_overrides.get(_pkey, _val)
for _answer_overrides in PROVIDER_ANSWER_PROMPTS.values():
    PROMPT_DEFAULTS.update(_answer_overrides)

from app.services.prompts.perplexity_defaults import (
    PERPLEXITY_ANSWER_SEARCH,
    PERPLEXITY_VISION_SEARCH,
)

PROMPT_DEFAULTS.update(
    {
        "perplexity_answer_search": PERPLEXITY_ANSWER_SEARCH,
        "perplexity_answer_direct": ANSWER_DIRECT,
        "perplexity_answer_meta": ANSWER_META,
        "perplexity_answer_document": ANSWER_DIRECT,
        "perplexity_answer_vision": ANSWER_DIRECT,
        "perplexity_vision_search": PERPLEXITY_VISION_SEARCH,
        "perplexity_follow_ups_system": FOLLOW_UPS_SYSTEM,
    }
)

from app.services.prompts.deepseek_defaults import DEEPSEEK_VISION_SEARCH

PROMPT_DEFAULTS["deepseek_vision_search"] = DEEPSEEK_VISION_SEARCH

DEFAULT_LLM_PROVIDER = "alice_flash"
DEFAULT_FREE_LLM_PROVIDER = "deepseek"
DEFAULT_SEARCH_PROVIDER = "yandex_search"
DEFAULT_VISION_PROVIDER = "deepseek"

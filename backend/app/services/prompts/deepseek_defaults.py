"""Промпты ответов DeepSeek. Правила те же, что у Alice: их требует интерфейс Glosix."""

from __future__ import annotations

from app.services.prompts.yandex_answer_core import (
    ANSWER_DIRECT,
    ANSWER_DOCUMENT,
    ANSWER_META,
    ANSWER_SEARCH,
    ANSWER_VISION,
)

DEEPSEEK_ANSWER_SEARCH = ANSWER_SEARCH
DEEPSEEK_ANSWER_META = ANSWER_META
DEEPSEEK_ANSWER_DIRECT = ANSWER_DIRECT
DEEPSEEK_ANSWER_DOCUMENT = ANSWER_DOCUMENT
DEEPSEEK_ANSWER_VISION = ANSWER_VISION

DEEPSEEK_VISION_SEARCH = (
    "По фото кратко напиши по-русски, что видно и что искать в интернете. "
    "Не добавляй того, чего на фото нет."
)

DEEPSEEK_ANSWER_PROMPT_IDS: dict[str, str] = {
    "deepseek_answer_search": DEEPSEEK_ANSWER_SEARCH,
    "deepseek_answer_meta": DEEPSEEK_ANSWER_META,
    "deepseek_answer_direct": DEEPSEEK_ANSWER_DIRECT,
    "deepseek_answer_document": DEEPSEEK_ANSWER_DOCUMENT,
    "deepseek_answer_vision": DEEPSEEK_ANSWER_VISION,
}

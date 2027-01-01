"""Маршрутизация vision: только описание фото vs выжимка + веб-поиск."""

from __future__ import annotations

import re

def _norm(q: str) -> str:
    return (q or "").strip().lower()


_IMAGE_DISPLAY_RE = re.compile(
    r"покаж(?:и|ите)\s+(?:мне\s+)?(?:фото|картин|изображ)|"
    r"show\s+me\s+(?:a\s+|the\s+|an\s+)?(?:photo|picture|image)|"
    r"найди\s+(?:мне\s+)?(?:фото|картин|изображ)|"
    r"пришли\s+(?:фото|картин|изображ)|"
    r"скинь\s+(?:фото|картин|изображ)",
    re.I,
)


def is_image_display_request(query: str) -> bool:
    """Запрос «покажи фото X» без вложения — текстовый ответ по теме, не vision."""
    q = _norm(query)
    if not q:
        return False
    if _IMAGE_DISPLAY_RE.search(q):
        return True
    return q.startswith("фото ") and len(q.split()) >= 2

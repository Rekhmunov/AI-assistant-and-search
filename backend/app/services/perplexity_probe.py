"""Проверка доступности Perplexity Agent API."""

from __future__ import annotations

import httpx

from app.core.config import Settings, get_settings
from app.services.perplexity import output_text_from_response
from app.services.perplexity_effort import normalize_effort


async def probe_perplexity(settings: Settings | None = None) -> dict:
    s = settings or get_settings()
    if not s.perplexity_configured:
        return {"ok": False, "error": "PERPLEXITY_API_KEY не задан в .env"}

    effort = normalize_effort(s.perplexity_model_lite, "fast")
    url = f"{s.perplexity_base_url.rstrip('/')}/v1/agent"
    payload = {
        "effort": effort,
        "max_output_tokens": 32,
        "tool_choice": "none",
        "input": "Ответь одним словом: ок",
    }
    headers = {
        "Authorization": f"Bearer {s.perplexity_api_key.strip()}",
        "Content-Type": "application/json",
    }
    proxy = (s.perplexity_http_proxy or "").strip() or None
    try:
        async with httpx.AsyncClient(timeout=45.0, proxy=proxy) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                detail = (resp.text or "")[:240]
                return {"ok": False, "error": f"HTTP {resp.status_code}: {detail}"}
            data = resp.json()
            text = output_text_from_response(data)[:80]
            return {
                "ok": True,
                "model": data.get("model") or effort,
                "effort": data.get("effort") or effort,
                "sample": text,
            }
    except httpx.HTTPError as e:
        return {"ok": False, "error": f"Сеть: {e}"}

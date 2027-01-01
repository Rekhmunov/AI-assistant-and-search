"""Уровни Perplexity Agent API для тарифов Lite и Pro."""

from __future__ import annotations

AGENT_EFFORTS = frozenset({"fast", "low", "medium", "high", "xhigh", "ultra"})

# Старые имена Sonar в .env переводим на уровни Agent API. Сам Sonar не вызывается.
_LEGACY_SONAR_EFFORT = {
    "sonar": "fast",
    "sonar-pro": "low",
    "sonar-reasoning": "low",
    "sonar-reasoning-pro": "low",
    "sonar-deep-research": "high",
}


def normalize_effort(raw: str | None, default: str) -> str:
    value = (raw or "").strip().lower()
    if value in _LEGACY_SONAR_EFFORT:
        return _LEGACY_SONAR_EFFORT[value]
    if value in AGENT_EFFORTS:
        return value
    return default

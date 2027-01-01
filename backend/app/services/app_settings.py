from typing import Any

import redis.asyncio as redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.app_setting import AppSetting
from app.services.prompts.catalog import PROMPT_CATALOG
from app.services.prompts.defaults import (
    DEFAULT_FREE_LLM_PROVIDER,
    DEFAULT_LLM_PROVIDER,
    DEFAULT_SEARCH_PROVIDER,
    PROMPT_DEFAULTS,
)
from app.services.prompts.router_defaults import (
    FLOW_ROUTER_SYSTEM,
    LEGACY_FLOW_ROUTER_SYSTEM,
    PREVIOUS_FLOW_ROUTER_SYSTEM,
)
from app.services.llm_runtime import fetch_llm_runtime_status
from app.services.providers.registry import (
    DEFAULT_IMAGE_GEN_PROVIDER,
    list_agent_llm_providers,
    list_free_llm_providers,
    list_image_gen_providers,
    list_llm_providers,
    list_search_providers,
    list_vision_providers,
)
from app.services.prompts.defaults import DEFAULT_VISION_PROVIDER

BASE_SETTING_KEYS: dict[str, type] = {
    "guest_searches_per_day": int,
    "free_searches_per_day": int,
    "pro_searches_per_day": int,
    "pro_price_rub": int,
    "global_yandex_requests_per_day": int,
    "maintenance_mode": bool,
    "site_closed": bool,
    "pro_purchase_disabled": bool,
    "bot_welcome_text": str,
    "bot_welcome_media_type": str,
    "bot_welcome_media_token": str,
    "bot_welcome_media_filename": str,
    "support_notify_max_user_ids": str,
    "llm_provider": str,
    "free_llm_provider": str,
    "agent_llm_provider": str,
    "search_provider": str,
    "vision_provider": str,
    "image_gen_provider": str,
    "video_gen_provider": str,
    "free_image_gens_per_day": int,
    "pro_image_gens_per_day": int,
    "guest_doc_gens_lifetime": int,
    "free_doc_gens_per_day": int,
    "pro_doc_gens_per_day": int,
    "generated_doc_ttl_hours": int,
    "upload_ttl_hours": int,
    "generated_image_ttl_hours": int,
    "max_upload_mb_free": int,
    "max_upload_mb_pro": int,
    "max_zip_mb_free": int,
    "max_zip_mb_pro": int,
    "yandex_metrica_counter_id": str,
    "yandex_webmaster_verification": str,
    "agent_template_visibility": str,
}

SETTING_KEYS: dict[str, type] = {
    **BASE_SETTING_KEYS,
    **{p.setting_key: str for p in PROMPT_CATALOG},
}

ENV_DEFAULTS: dict[str, str] = {
    "guest_searches_per_day": "guest_searches_per_day",
    "free_searches_per_day": "free_searches_per_day",
    "pro_searches_per_day": "pro_searches_per_day",
    "pro_image_gens_per_day": "pro_image_gens_per_day",
    "free_image_gens_per_day": "free_image_gens_per_day",
    "guest_doc_gens_lifetime": "guest_doc_gens_lifetime",
    "free_doc_gens_per_day": "free_doc_gens_per_day",
    "pro_doc_gens_per_day": "pro_doc_gens_per_day",
    "generated_doc_ttl_hours": "generated_doc_ttl_hours",
    "upload_ttl_hours": "upload_ttl_hours",
    "generated_image_ttl_hours": "generated_image_ttl_hours",
    "pro_price_rub": "pro_price_rub",
    "global_yandex_requests_per_day": "global_yandex_requests_per_day",
    "maintenance_mode": "false",
    "site_closed": "false",
    "pro_purchase_disabled": "false",
    "bot_welcome_text": (
        "Продолжая пользоваться ботом, вы принимаете Пользовательское соглашение.\n\n"
        "Привет! Нажмите кнопку ниже, чтобы открыть Glosix."
    ),
    "bot_welcome_media_type": "none",
    "bot_welcome_media_token": "",
    "bot_welcome_media_filename": "",
    "support_notify_max_user_ids": "",
    "yandex_metrica_counter_id": "",
    "yandex_webmaster_verification": "",
}


def _retire_provider_setting(key: str, value: Any) -> Any:
    """Снятые провайдеры больше не выбираются, даже если они остались в базе."""
    if key == "llm_provider" and value in {"anthropic_claude", "gigachat", "perplexity", "yandex_gpt"}:
        return DEFAULT_LLM_PROVIDER
    if key == "free_llm_provider" and value in {"gigachat", "yandex_gpt", "alice_flash"}:
        return DEFAULT_FREE_LLM_PROVIDER
    if key == "agent_llm_provider" and value in {"anthropic_claude", "gigachat"}:
        return ""
    if key == "agent_llm_provider" and value == "yandex_gpt":
        return "alice_flash"
    if key == "search_provider" and value == "claude_search":
        return DEFAULT_SEARCH_PROVIDER
    if key == "vision_provider":
        return DEFAULT_VISION_PROVIDER
    if key == "image_gen_provider":
        return DEFAULT_IMAGE_GEN_PROVIDER
    if key == "prompt_flow_router_system" and isinstance(value, str):
        if value.strip() in {
            LEGACY_FLOW_ROUTER_SYSTEM.strip(),
            PREVIOUS_FLOW_ROUTER_SYSTEM.strip(),
        }:
            return FLOW_ROUTER_SYSTEM
    return value


def _redis_key(key: str) -> str:
    return f"setting:{key}"


def _parse_value(key: str, raw: str) -> Any:
    kind = SETTING_KEYS.get(key, str)
    if kind is bool:
        return raw.lower() in ("1", "true", "yes", "on")
    if kind is int:
        try:
            return int(float(str(raw).strip()))
        except (TypeError, ValueError):
            fallback = default_for_key(key)
            return int(fallback)
    return raw


def _serialize_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def default_for_key(key: str, settings: Settings | None = None) -> Any:
    settings = settings or get_settings()
    if key.startswith("prompt_"):
        prompt_id = key.removeprefix("prompt_")
        return PROMPT_DEFAULTS.get(prompt_id, "")
    if key == "llm_provider":
        return DEFAULT_LLM_PROVIDER
    if key == "free_llm_provider":
        return DEFAULT_FREE_LLM_PROVIDER
    if key == "agent_llm_provider":
        return ""  # пусто → автовыбор в factory.py
    if key == "search_provider":
        return DEFAULT_SEARCH_PROVIDER
    if key == "vision_provider":
        return DEFAULT_VISION_PROVIDER
    if key == "image_gen_provider":
        return DEFAULT_IMAGE_GEN_PROVIDER
    env_attr = ENV_DEFAULTS.get(key)
    if env_attr and hasattr(settings, env_attr):
        return getattr(settings, env_attr)
    if key == "max_upload_mb_free":
        return 8
    if key == "max_upload_mb_pro":
        return 15
    if key == "max_zip_mb_free":
        return 25
    if key == "max_zip_mb_pro":
        return 150
    if key == "maintenance_mode":
        return False
    if key == "site_closed":
        return False
    if key == "pro_purchase_disabled":
        return False
    if key == "bot_welcome_text":
        return ENV_DEFAULTS["bot_welcome_text"]
    if key == "bot_welcome_media_type":
        return ENV_DEFAULTS["bot_welcome_media_type"]
    if key in {"bot_welcome_media_token", "bot_welcome_media_filename"}:
        return ""
    return ""


async def sync_settings_cache(db: AsyncSession, redis_client: redis.Redis) -> None:
    try:
        result = await db.execute(select(AppSetting))
        rows = result.scalars().all()
        for row in rows:
            try:
                await redis_client.set(_redis_key(row.key), row.value)
            except Exception:
                pass
    except Exception:
        pass


async def get_setting(
    key: str,
    db: AsyncSession,
    redis_client: redis.Redis,
    settings: Settings | None = None,
) -> Any:
    settings = settings or get_settings()
    try:
        cached = await redis_client.get(_redis_key(key))
        if cached is not None:
            return _retire_provider_setting(key, _parse_value(key, cached))
    except Exception:
        pass

    try:
        result = await db.execute(select(AppSetting).where(AppSetting.key == key))
        row = result.scalar_one_or_none()
        if row:
            try:
                await redis_client.set(_redis_key(row.key), row.value)
            except Exception:
                pass
            return _retire_provider_setting(key, _parse_value(key, row.value))
    except Exception:
        pass

    return default_for_key(key, settings)


async def set_setting(
    key: str,
    value: Any,
    db: AsyncSession,
    redis_client: redis.Redis,
    admin_id: Any,
) -> AppSetting:
    if key not in SETTING_KEYS:
        raise ValueError(f"Unknown setting: {key}")

    serialized = _serialize_value(value)
    result = await db.execute(select(AppSetting).where(AppSetting.key == key))
    row = result.scalar_one_or_none()
    if row:
        row.value = serialized
        row.updated_by_admin_id = admin_id
    else:
        row = AppSetting(key=key, value=serialized, updated_by_admin_id=admin_id)
        db.add(row)

    await db.flush()
    await redis_client.set(_redis_key(key), serialized)
    return row


async def list_settings(db: AsyncSession, redis_client: redis.Redis) -> dict[str, Any]:
    settings = get_settings()
    out: dict[str, Any] = {}
    for key in SETTING_KEYS:
        out[key] = await get_setting(key, db, redis_client, settings)
    out["yandex_configured"] = settings.yandex_configured
    out["anthropic_configured"] = settings.anthropic_configured
    out["deepseek_configured"] = settings.deepseek_configured
    out["gigachat_configured"] = settings.gigachat_configured
    out["environment"] = settings.environment
    return out


async def list_settings_bundle(db: AsyncSession, redis_client: redis.Redis) -> dict[str, Any]:
    settings = get_settings()
    flat = await list_settings(db, redis_client)
    prompts = []
    for p in PROMPT_CATALOG:
        prompts.append(
            {
                "id": p.id,
                "label": p.label,
                "group": p.group,
                "provider": p.provider,
                "setting_key": p.setting_key,
                "description": p.description,
                "rows": p.rows,
                "value": str(flat.get(p.setting_key) or p.default),
                "default": p.default,
            }
        )
    llm_runtime = await fetch_llm_runtime_status(db, redis_client, settings)
    return {
        "settings": flat,
        "llm_runtime": llm_runtime,
        "llm_providers": [
            {"id": x.id, "label": x.label, "configured": x.configured, "hint": x.hint}
            for x in list_llm_providers(settings)
        ],
        "free_llm_providers": [
            {"id": x.id, "label": x.label, "configured": x.configured, "hint": x.hint}
            for x in list_free_llm_providers(settings)
        ],
        "search_providers": [
            {"id": x.id, "label": x.label, "configured": x.configured, "hint": x.hint}
            for x in list_search_providers(settings)
        ],
        "vision_providers": [
            {"id": x.id, "label": x.label, "configured": x.configured, "hint": x.hint}
            for x in list_vision_providers(settings)
        ],
        "image_gen_providers": [
            {"id": x.id, "label": x.label, "configured": x.configured, "hint": x.hint}
            for x in list_image_gen_providers(settings)
        ],
        "agent_llm_providers": [
            {"id": x.id, "label": x.label, "configured": x.configured, "hint": x.hint}
            for x in list_agent_llm_providers(settings)
        ],
        "prompts": prompts,
    }

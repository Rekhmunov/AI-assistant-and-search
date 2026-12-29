"""Пока сайт закрыт, публичные запросы получают заглушку, админка и служебные пути остаются открытыми."""

from __future__ import annotations

from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response

from app.services.site_closed import SITE_CLOSED_HTML, max_miniapp_init_data_ok, site_closed_path_allowed


class SiteClosedMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.method == "OPTIONS" or site_closed_path_allowed(request.url.path):
            return await call_next(request)

        closed = await _site_is_closed()
        if not closed or _max_miniapp_request(request):
            return await call_next(request)

        accept = (request.headers.get("accept") or "").lower()
        wants_html = "text/html" in accept or not request.url.path.startswith("/api/")
        if wants_html and not request.url.path.startswith("/api/"):
            return HTMLResponse(
                SITE_CLOSED_HTML,
                status_code=503,
                headers={"Cache-Control": "no-store", "Retry-After": "120"},
            )
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Сайт временно закрыт. Мы скоро вернёмся.",
                "site_closed": True,
            },
            headers={"Cache-Control": "no-store", "Retry-After": "120"},
        )


def _max_miniapp_request(request: Request) -> bool:
    return max_miniapp_init_data_ok(request.headers.get("x-max-init-data"))


async def _site_is_closed() -> bool:
    try:
        from app.api.deps import get_redis
        from app.core.database import async_session_factory
        from app.services.app_settings import get_setting

        redis_client = await get_redis()
        async with async_session_factory() as db:
            return bool(await get_setting("site_closed", db, redis_client))
    except Exception:
        return False

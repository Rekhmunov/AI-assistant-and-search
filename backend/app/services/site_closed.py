"""Закрытие публичного сайта: страница-заглушка и список путей, которые остаются открытыми."""

from __future__ import annotations

SITE_CLOSED_HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex, nofollow, noarchive" />
  <title>Glosix — сайт временно закрыт</title>
  <style>
    :root { color-scheme: light; }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100dvh;
      display: grid;
      place-items: center;
      padding: 36px 20px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #17363b;
      background: linear-gradient(180deg, #f7f6f1 0%, #eef3f2 100%);
    }
    main {
      width: min(620px, 100%);
      background: rgba(255,255,255,0.9);
      border: 1px solid #fff;
      border-radius: 32px;
      padding: 36px 40px 32px;
      box-shadow: 0 24px 60px rgba(28, 48, 52, 0.08);
    }
    .mark { font-weight: 750; letter-spacing: -0.04em; font-size: 22px; }
    .status { margin-top: 6px; color: #20808d; font-size: 13px; font-weight: 650; }
    .qm {
      margin: 28px 0 -8px;
      color: rgba(32, 128, 141, 0.28);
      font-family: Georgia, "Times New Roman", serif;
      font-size: 84px;
      line-height: 0.7;
    }
    .quote {
      margin: 0;
      max-width: 16em;
      font-family: Georgia, "Times New Roman", serif;
      font-size: clamp(28px, 4.4vw, 42px);
      line-height: 1.18;
      letter-spacing: -0.03em;
    }
    h1 {
      margin: 28px 0 10px;
      font-size: 15px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: #6a7b7e;
    }
    p { margin: 0; color: #5d6b6e; line-height: 1.6; font-size: 16px; }
    .meta { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 26px; }
    .meta span {
      padding: 8px 12px;
      border-radius: 999px;
      background: #f3f7f6;
      border: 1px solid #e4eeec;
      color: #2d4a4e;
      font-size: 13px;
      font-weight: 600;
    }
  </style>
</head>
<body>
  <main>
    <div class="mark">Glosix</div>
    <div class="status">Сервис на паузе</div>
    <div class="qm" aria-hidden="true">“</div>
    <p class="quote">Даже ассистенту иногда нужно подумать в тишине.</p>
    <h1>Сайт временно закрыт</h1>
    <p>Мы обновляем поиск, чат и генерацию. Можно не обновлять страницу: она сама откроется, когда работы закончатся.</p>
    <div class="meta"><span>История сохранится</span><span>Подписка на месте</span><span>Ничего делать не нужно</span></div>
  </main>
</body>
</html>
"""

_OPEN_PREFIXES = (
    "/health",
    "/api/health",
    "/api/config/public",
    "/api/admin",
    "/api/bot/",
    "/api/payments/webhook",
)


def max_miniapp_init_data_ok(init_data: str | None) -> bool:
    raw = (init_data or "").strip()
    if not raw:
        return False
    from app.core.config import get_settings
    from app.core.security import validate_max_init_data

    settings = get_settings()
    if settings.skip_init_data_validation and settings.environment.strip().lower() != "production":
        return True
    return validate_max_init_data(raw, settings.bot_token)


def site_closed_path_allowed(path: str) -> bool:
    clean = (path or "/").split("?", 1)[0]
    if clean.startswith("/yandex_") and clean.endswith(".html"):
        return True
    return any(clean == prefix or clean.startswith(prefix) for prefix in _OPEN_PREFIXES)

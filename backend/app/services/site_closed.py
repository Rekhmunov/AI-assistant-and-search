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
      padding: 32px 20px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #1f1f1f;
      background:
        radial-gradient(1200px 500px at 50% -10%, rgba(32, 128, 141, 0.16), transparent 60%),
        #f3f3ef;
    }
    main {
      width: min(560px, 100%);
      background: #fff;
      border: 1px solid #e8e8e3;
      border-radius: 24px;
      padding: 36px 32px 32px;
      box-shadow: 0 18px 50px rgba(31, 31, 31, 0.06);
    }
    .mark {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      letter-spacing: -0.03em;
      font-size: 22px;
    }
    .dot {
      width: 12px;
      height: 12px;
      border-radius: 50%;
      background: #20808d;
      box-shadow: 0 0 0 6px rgba(32, 128, 141, 0.12);
    }
    h1 {
      margin: 22px 0 12px;
      font-size: clamp(28px, 5vw, 40px);
      line-height: 1.1;
      letter-spacing: -0.04em;
    }
    p { margin: 0; color: #5c5c5c; line-height: 1.55; font-size: 16px; }
    .quote {
      margin: 0 0 14px;
      color: #1f1f1f;
      font-size: 18px;
      line-height: 1.45;
      font-weight: 600;
    }
    .note {
      margin-top: 22px;
      padding: 14px 16px;
      border-radius: 14px;
      background: #f7f7f4;
      color: #3d3d3d;
      font-size: 14px;
    }
  </style>
</head>
<body>
  <main>
    <div class="mark"><span class="dot" aria-hidden="true"></span> Glosix</div>
    <h1>Сайт временно закрыт</h1>
    <p class="quote">Даже ассистенту иногда нужно подумать в тишине.</p>
    <p>Мы обновляем сервис и скоро снова откроем поиск, чат и генерацию. Возвращаться никуда не нужно — эта страница сама сменится, когда работы закончатся.</p>
    <div class="note">Если вы уже пользовались Glosix, история и подписка сохранятся. Спасибо, что подождали.</div>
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

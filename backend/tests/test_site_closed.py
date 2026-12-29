"""Закрытие сайта: какие пути остаются доступны."""

from app.services.site_closed import site_closed_path_allowed


def test_public_pages_are_closed():
    assert site_closed_path_allowed("/") is False
    assert site_closed_path_allowed("/blog") is False
    assert site_closed_path_allowed("/api/search") is False
    assert site_closed_path_allowed("/api/threads") is False


def test_admin_bot_and_health_stay_open():
    assert site_closed_path_allowed("/health") is True
    assert site_closed_path_allowed("/api/health") is True
    assert site_closed_path_allowed("/api/config/public") is True
    assert site_closed_path_allowed("/api/admin/settings") is True
    assert site_closed_path_allowed("/api/bot/webhook") is True
    assert site_closed_path_allowed("/api/payments/webhook") is True
    assert site_closed_path_allowed("/yandex_ab12.html") is True

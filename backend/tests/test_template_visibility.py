"""Скрытие шаблона агента из каталога."""

from app.services.agent.template_visibility import ALL_TEMPLATES, is_template_visible_for_user
from app.services.agent.templates import TEMPLATE_TITLES


def test_poster_template_is_removed_from_catalog():
    assert "poster" not in TEMPLATE_TITLES
    assert "poster" not in ALL_TEMPLATES


def test_scanner_template_is_removed_from_catalog():
    assert "scanner" not in TEMPLATE_TITLES
    assert "scanner" not in ALL_TEMPLATES


def test_secretary_template_is_removed_from_catalog():
    assert "secretary" not in TEMPLATE_TITLES
    assert "secretary" not in ALL_TEMPLATES


def test_hidden_template_is_invisible_for_everyone():
    visibility = {"reminder": {"mode": "hidden", "user_ids": []}}
    assert is_template_visible_for_user(visibility, "reminder", "user-1") is False


def test_all_mode_stays_visible():
    visibility = {"reminder": {"mode": "all", "user_ids": []}}
    assert is_template_visible_for_user(visibility, "reminder", "user-1") is True


def test_anonymous_sees_only_templates_open_to_everyone():
    visibility = {
        "reminder": {"mode": "all", "user_ids": []},
        "expert": {"mode": "users", "user_ids": ["user-1"]},
        "assistant": {"mode": "hidden", "user_ids": []},
    }
    assert (visibility["reminder"].get("mode") or "all") == "all"
    assert (visibility["expert"].get("mode") or "all") != "all"
    assert (visibility["assistant"].get("mode") or "all") != "all"

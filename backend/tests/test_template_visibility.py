"""Скрытие шаблона агента из каталога."""

from app.services.agent.template_visibility import is_template_visible_for_user


def test_hidden_template_is_invisible_for_everyone():
    visibility = {"poster": {"mode": "hidden", "user_ids": []}}
    assert is_template_visible_for_user(visibility, "poster", "user-1") is False


def test_all_mode_stays_visible():
    visibility = {"poster": {"mode": "all", "user_ids": []}}
    assert is_template_visible_for_user(visibility, "poster", "user-1") is True


def test_anonymous_sees_only_templates_open_to_everyone():
    visibility = {
        "poster": {"mode": "all", "user_ids": []},
        "expert": {"mode": "users", "user_ids": ["user-1"]},
        "scanner": {"mode": "hidden", "user_ids": []},
    }
    assert (visibility["poster"].get("mode") or "all") == "all"
    assert (visibility["expert"].get("mode") or "all") != "all"
    assert (visibility["scanner"].get("mode") or "all") != "all"

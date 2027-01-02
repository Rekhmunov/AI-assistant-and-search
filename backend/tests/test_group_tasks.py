from datetime import datetime, timezone

from types import SimpleNamespace

from app.services.agent.group_tasks import append_task_message, next_task_run, parse_task_result
from app.services.xlsx_builder import build_report_xlsx_bytes


def test_parse_task_result_reads_json_block():
    raw = """```json
{"columns":["Фирма","Остаток"],"rows":[{"Фирма":"Альфа","Остаток":"12","_message_id":"m1"}]}
```"""
    columns, rows = parse_task_result(raw)
    assert columns == ["Фирма", "Остаток"]
    assert rows[0]["Фирма"] == "Альфа"
    assert rows[0]["_message_id"] == "m1"


def test_next_task_run_weekly_friday():
    now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)  # Saturday
    nxt = next_task_run(schedule="weekly", time_hm="18:00", weekday="fri", tz_name="Europe/Moscow", now=now)
    assert nxt is not None
    local = nxt.astimezone(timezone.utc)
    assert local.weekday() == 4
    assert next_task_run(schedule="manual", time_hm="18:00", weekday="fri", tz_name="Europe/Moscow", now=now) is None


def test_task_matches_any_selected_group():
    from app.services.agent.group_tasks import task_chat_ids

    agent = SimpleNamespace(max_chat_id=10, config={"max_chat_ids": [10, 20]})
    assert task_chat_ids(agent) == [10, 20]


def test_image_only_message_is_kept():
    agent = SimpleNamespace(config={})
    saved = append_task_message(
        agent,
        text="",
        author="Склад",
        message_id="img-1",
        images=[{"storage_key": "user/file.jpg", "media_type": "image/jpeg"}],
    )
    assert saved is True
    assert agent.config["message_buffer"][0]["images"][0]["storage_key"] == "user/file.jpg"


def test_task_xlsx_is_workbook():
    data = build_report_xlsx_bytes(["Фирма", "Остаток"], [["Альфа", "12"]])
    assert data[:2] == b"PK"

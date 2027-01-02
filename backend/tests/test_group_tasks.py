from datetime import datetime, timezone

from app.services.agent.group_tasks import next_task_run, parse_task_result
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


def test_task_xlsx_is_workbook():
    data = build_report_xlsx_bytes(["Фирма", "Остаток"], [["Альфа", "12"]])
    assert data[:2] == b"PK"

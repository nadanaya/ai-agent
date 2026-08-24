from __future__ import annotations

from datetime import datetime

from ai_agent.dev_events.workflow import import_dev_events, parse_dev_event_markdown
from ai_agent.db.fake import FakeRepository
from ai_agent.schedule.notifications import (
    build_notification_plans,
    format_notification_message,
)


README_SAMPLE = """
## `26년 07월` - __[AX 해커톤](https://example.com/ax)__ - 분류: `온라인`, `무료`, `대회`, `AI` - 주최: 조코딩 - 접수: 06. 23(화) ~ 07.
10(금)
- __[Backend Meetup](https://example.com/backend)__ - 분류: `오프라인`, `유료`, `모임` - 주최: TSBM - 일시: 07. 14(화) 19:30 ~ 22:00
## `26년 08월`
- __[AI 공모전](https://example.com/ai)__ - 분류: `온라인`, `무료`, `대회`, `AI` - 주최: 진흥원 - 접수: 06. 12(금) ~ 08. 04(화) 18:00
"""


def test_parse_dev_event_markdown_uses_registration_end_as_deadline() -> None:
    events = parse_dev_event_markdown(README_SAMPLE)

    assert events[0]["title"] == "AX 해커톤"
    assert events[0]["deadline_kind"] == "registration"
    assert events[0]["due_at"] == "2026-07-10T23:59:00+09:00"
    assert events[1]["deadline_kind"] == "event"
    assert events[1]["due_at"] == "2026-07-14T22:00:00+09:00"
    assert events[2]["due_at"] == "2026-08-04T18:00:00+09:00"


def test_import_dev_events_replaces_old_tasks_and_creates_notification_plans() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-old",
                "project_id": 7,
                "title": "DuckDB spatial 테스트 데이터 검증",
                "status": "in_progress",
                "due_at": "2026-07-24T09:00:00+09:00",
                "schedule_status": "overdue",
            }
        ]
    )

    result = import_dev_events(
        {
            "project_id": 7,
            "markdown": README_SAMPLE,
            "now": "2026-07-11T00:00:00+09:00",
        },
        repo=repo,
    )

    assert result["status"] == "success"
    assert result["data"]["cancelled_task_count"] == 1
    assert result["data"]["saved_task_count"] == 2
    assert result["data"]["notification_plan_count"] > 0
    assert repo.tasks[0]["status"] == "cancelled"
    active_titles = [task["title"] for task in repo.tasks if task["status"] != "cancelled"]
    assert active_titles == ["Backend Meetup", "AI 공모전"]
    assert all(
        task["metadata"]["source"] == "brave-people/Dev-Event"
        for task in repo.tasks
        if task["status"] != "cancelled"
    )


def test_overdue_dev_event_notification_mentions_plus_2_and_plus_7() -> None:
    task = {
        "id": "task-1",
        "title": "AX 해커톤",
        "due_at": "2026-07-10T23:59:00+09:00",
    }

    plus_2_plans = build_notification_plans(
        task,
        now=datetime.fromisoformat("2026-07-12T23:59:00+09:00"),
        status="overdue",
    )
    plus_7_plans = build_notification_plans(
        task,
        now=datetime.fromisoformat("2026-07-17T23:59:00+09:00"),
        status="overdue",
    )

    plus_2 = [plan for plan in plus_2_plans if plan["notification_type"] == "d_plus_2"][0]
    plus_7 = [plan for plan in plus_7_plans if plan["notification_type"] == "d_plus_7"][0]
    assert "+2일 초과되었습니다." in format_notification_message(plus_2)
    assert "+7일 초과되었습니다." in format_notification_message(plus_7)

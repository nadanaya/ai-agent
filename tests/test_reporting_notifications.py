from __future__ import annotations

from ai_agent import generate_final_report
from ai_agent.db.fake import FakeRepository


def test_generate_final_report_counts_all_notification_plans_from_db() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "title": "알림 에이전트 점검",
                "status": "in_progress",
                "schedule_status": "overdue",
            }
        ]
    )
    for notification_type, status in [
        ("d_1", "sent"),
        ("d_day", "sent"),
        ("d_plus_2", "planned"),
    ]:
        repo.save_notification_plan(
            {
                "project_task_id": "task-1",
                "notification_type": notification_type,
                "intensity": "strong",
                "planned_at": "2026-07-26T09:00:00+09:00",
                "status": status,
                "metadata": {
                    "task_title": "알림 에이전트 점검",
                    "schedule_status": "overdue",
                    "due_at": "2026-07-24T09:00:00+09:00",
                    "dedupe_key": f"task-1:{notification_type}",
                },
            }
        )

    result = generate_final_report({"project_id": 7}, repo=repo)

    assert result["status"] == "success"
    markdown = result["data"]["report_markdown"]
    assert "## 알림 현황" in markdown
    assert "전체 알림 계획은 3개입니다." in markdown
    assert "대기 1개, 발송 2개" in markdown

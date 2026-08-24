from __future__ import annotations

from ai_agent import (
    dispatch_due_notifications,
    extract_contribution_evidence,
    generate_final_report,
    score_project,
    summarize_meeting,
    track_schedule,
)
from ai_agent.db.fake import FakeRepository
from ai_agent.llm.fake import FakeLLMClient


def test_summarize_meeting_creates_summary_and_action_items() -> None:
    repo = FakeRepository()
    result = summarize_meeting(
        {
            "project_id": 7,
            "thread_id": "thread-1",
            "base_date": "2026-07-05",
            "raw_chat": "회의에서 API 연동을 마무리하고 다음 주까지 문서를 정리하기로 했다.",
        },
        repo=repo,
        llm=FakeLLMClient(),
    )

    assert result["status"] == "success"
    assert result["data"]["meeting_data"]["summary"]
    assert result["data"]["meeting_data"]["action_items"]
    assert result["data"]["saved_task_count"] == 1


def test_summarize_meeting_generates_virtual_chat_when_missing() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_name_raw": "Alice",
                "title": "parser fix",
                "status": "todo",
                "due_at": "2026-07-05T09:00:00+09:00",
            }
        ]
    )

    result = summarize_meeting(
        {"project_id": 7},
        repo=repo,
        llm=FakeLLMClient(),
    )

    assert result["status"] == "success"
    assert result["data"]["generated_raw_chat"] is True
    assert result["data"]["saved_task_count"] == 1
    assert repo.meeting_drafts[0]["raw_chat"]


def test_extract_contribution_evidence_filters_noise_and_saves_events() -> None:
    repo = FakeRepository()
    result = extract_contribution_evidence(
        {
            "project_id": 7,
            "raw_chat": "\n".join(
                [
                    "[2026-03-12 10:00] 김규식: 오늘 날씨 좋네요",
                    "[2026-03-12 10:01] 김주희: 액션 아이템 담당자와 마감일을 정리했습니다 task-123",
                    "[2026-03-12 10:02] 한지민: 인증 버그 원인을 분석하고 대안을 제시했습니다",
                    "[2026-03-12 10:03] 김나영: PR #42 리뷰 피드백 확인했습니다",
                ]
            ),
        },
        repo=repo,
    )

    assert result["status"] == "success"
    events = result["data"]["events"]
    assert [event["contribution_type"] for event in events] == [
        "coordination",
        "problem_solving",
        "support",
    ]
    assert events[0]["linked_entities"] == ["task-123"]
    assert result["data"]["saved_evidence_count"] == 3
    assert len(repo.evidence) == 3
    assert repo.evidence[0]["metadata"]["actor"] == "김주희"


def test_extract_contribution_evidence_loads_stored_meeting_chat() -> None:
    repo = FakeRepository()
    repo.save_meeting_draft(
        {
            "project_id": 7,
            "thread_id": "thread-1",
            "raw_chat": "[2026-03-12 10:01] Alice: opened PR #42 and committed parser fix",
            "meeting_data": {"action_items": []},
        }
    )

    result = extract_contribution_evidence({"project_id": 7}, repo=repo)

    assert result["status"] == "success"
    assert result["data"]["saved_evidence_count"] == 1
    assert result["data"]["events"][0]["actor"] == "Alice"
    assert result["data"]["events"][0]["source_ref"].startswith("meeting:summary-1")


def test_extract_contribution_evidence_creates_virtual_chat_when_missing() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_name_raw": "Alice",
                "title": "parser fix",
                "status": "todo",
                "due_at": "2026-07-05T09:00:00+09:00",
            }
        ]
    )

    result = extract_contribution_evidence({"project_id": 7}, repo=repo)

    assert result["status"] == "success"
    assert result["data"]["saved_evidence_count"] == 1
    assert result["data"]["events"][0]["actor"] == "Alice"
    assert result["warnings"][0]["code"] == "virtual_meeting_source_created"
    assert repo.meeting_drafts[0]["raw_chat"]


def test_track_schedule_returns_notification_plan_for_overdue_task() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "문서 정리",
                "status": "todo",
                "due_at": "2026-07-04T00:00:00+09:00",
                "completed_at": None,
                "schedule_status": "not_submitted",
            }
        ]
    )

    result = track_schedule(
        {"project_id": 7, "now": "2026-07-06T12:00:00+09:00"}, repo=repo
    )

    assert result["status"] == "success"
    assert result["data"]["updated_tasks"][0]["schedule_status"] == "overdue"
    assert result["data"]["notification_plan"]
    assert any(
        plan["notification_type"] == "d_plus_2"
        for plan in result["data"]["notification_plan"]
    )


def test_track_schedule_does_not_backfill_completed_or_past_milestone_alerts() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-done",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "완료된 작업",
                "status": "done",
                "due_at": "2026-07-05T09:00:00+09:00",
                "completed_at": "2026-07-04T09:00:00+09:00",
                "schedule_status": "not_submitted",
            },
            {
                "id": "task-overdue",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "지난 작업",
                "status": "in_progress",
                "due_at": "2026-07-24T09:00:00+09:00",
                "completed_at": None,
                "schedule_status": "not_submitted",
            },
        ]
    )

    result = track_schedule(
        {"project_id": 7, "now": "2026-07-26T18:30:00+09:00"},
        repo=repo,
    )

    assert result["status"] == "success"
    assert [plan["notification_type"] for plan in result["data"]["notification_plan"]] == [
        "d_plus_2",
    ]

    second = track_schedule(
        {"project_id": 7, "now": "2026-07-26T18:31:00+09:00"},
        repo=repo,
    )

    assert second["status"] == "success"
    assert len(repo.notification_plans) == 1


def test_dispatch_due_notifications_marks_plans_as_sent() -> None:
    repo = FakeRepository()
    repo.save_notification_plan(
        {
            "project_task_id": "task-1",
            "project_id": 7,
            "notification_type": "d_day",
            "intensity": "strong",
            "planned_at": "2026-07-05T09:00:00+09:00",
            "metadata": {
                "task_title": "문서 정리",
                "due_at": "2026-07-05T09:00:00+09:00",
                "schedule_status": "not_submitted",
            },
        }
    )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-05T12:00:00+09:00"},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["created_plan_count"] == 0
    assert result["data"]["dispatched_count"] == 1
    assert result["data"]["skipped_count"] == 0
    assert repo.notification_plans[0]["status"] == "sent"
    assert "문서 정리" in sent[0]


def test_dispatch_due_notifications_sends_next_plans_when_none_are_due() -> None:
    repo = FakeRepository()
    repo.save_notification_plan(
        {
            "project_task_id": "task-1",
            "project_id": 7,
            "notification_type": "d_day",
            "intensity": "strong",
            "planned_at": "2026-07-30T09:00:00+09:00",
            "metadata": {
                "task_title": "AWSKRUG 부산 소모임",
                "due_at": "2026-07-30T09:00:00+09:00",
                "schedule_status": "not_submitted",
            },
        }
    )
    repo.save_notification_plan(
        {
            "project_task_id": "task-2",
            "project_id": 7,
            "notification_type": "d_1",
            "intensity": "strong",
            "planned_at": "2026-07-31T09:00:00+09:00",
            "metadata": {
                "task_title": "GIWA GASOK",
                "due_at": "2026-08-01T09:00:00+09:00",
                "schedule_status": "not_submitted",
            },
        }
    )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-29T13:30:00+09:00", "limit": 1},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["dispatch_mode"] == "next"
    assert result["data"]["dispatched_count"] == 1
    assert repo.notification_plans[0]["status"] == "sent"
    assert repo.notification_plans[1]["status"] == "planned"
    assert "AWSKRUG 부산 소모임" in sent[0]


def test_dispatch_due_notifications_skips_duplicate_and_obsolete_plans() -> None:
    repo = FakeRepository()
    for notification_id, schedule_status in [
        ("old-1", "early"),
        ("dup-1", "overdue"),
        ("dup-2", "overdue"),
    ]:
        repo.notification_plans.append(
            {
                "id": notification_id,
                "project_task_id": "task-1",
                "project_id": 7,
                "notification_type": "schedule_status",
                "intensity": "strong",
                "planned_at": "2026-07-05T09:00:00+09:00",
                "metadata": {
                    "task_title": "문서 정리",
                    "due_at": "2026-07-05T09:00:00+09:00",
                    "schedule_status": schedule_status,
                    "dedupe_key": f"task-1:schedule_status:2026-07-05:{schedule_status}",
                },
            }
        )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-05T12:00:00+09:00"},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["dispatched_count"] == 0
    assert result["data"]["skipped_count"] == 3
    assert len(sent) == 0


def test_dispatch_due_notifications_creates_missing_overdue_plan() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "문서 정리",
                "status": "in_progress",
                "due_at": "2026-07-05T09:00:00+09:00",
                "completed_at": None,
                "schedule_status": "not_submitted",
            }
        ]
    )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-07T12:00:00+09:00"},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["created_plan_count"] == 1
    assert result["data"]["dispatched_count"] == 1
    assert repo.notification_plans[0]["status"] == "sent"
    assert "문서 정리" in sent[0]


def test_dispatch_due_notifications_reconciles_missing_plans_even_when_due_exists() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "DuckDB spatial 테스트 데이터 검증",
                "status": "in_progress",
                "due_at": "2026-07-24T09:00:00+09:00",
                "completed_at": None,
                "schedule_status": "overdue",
            }
        ]
    )
    for notification_type in ["schedule_status", "d_plus_1", "d_plus_2"]:
        repo.save_notification_plan(
            {
                "project_task_id": "task-1",
                "project_id": 7,
                "notification_type": notification_type,
                "intensity": "strong",
                "planned_at": "2026-07-26T09:00:00+09:00",
                "metadata": {
                    "task_title": "DuckDB spatial 테스트 데이터 검증",
                    "due_at": "2026-07-24T09:00:00+09:00",
                    "schedule_status": "overdue",
                    "dedupe_key": f"task-1:{notification_type}:2026-07-24T09:00:00+09:00:overdue",
                },
            }
        )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-26T10:00:00+09:00"},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["created_plan_count"] == 0
    assert result["data"]["dispatched_count"] == 1
    assert result["data"]["skipped_count"] == 2
    assert {plan["notification_type"] for plan in repo.notification_plans} == {
        "schedule_status",
        "d_plus_1",
        "d_plus_2",
    }
    assert len(sent) == 1


def test_dispatch_due_notifications_does_not_recreate_sent_overdue_plan_type() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "title": "DuckDB spatial 테스트 데이터 검증",
                "status": "in_progress",
                "due_at": "2026-07-24T09:00:00+00:00",
                "completed_at": None,
                "schedule_status": "overdue",
            }
        ]
    )
    repo.notification_plans.append(
        {
            "id": "notification-sent",
            "project_task_id": "task-1",
            "project_id": 7,
            "notification_type": "d_plus_2",
            "intensity": "strong",
            "planned_at": "2026-07-26T09:00:00+09:00",
            "status": "sent",
            "metadata": {
                "task_title": "DuckDB spatial 테스트 데이터 검증",
                "due_at": "2026-07-24T09:00:00+00:00",
                "schedule_status": "overdue",
                "dedupe_key": "task-1:d_plus_2:2026-07-24T09:00:00+00:00:overdue",
            },
        }
    )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-26T11:11:00+09:00"},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["created_plan_count"] == 0
    assert result["data"]["dispatched_count"] == 0
    assert len(repo.notification_plans) == 1
    assert sent == []


def test_dispatch_due_notifications_recreates_sent_overdue_plan() -> None:
    repo = FakeRepository(
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "문서 정리",
                "status": "in_progress",
                "due_at": "2026-07-05T09:00:00+09:00",
                "completed_at": None,
                "schedule_status": "overdue",
            }
        ]
    )
    repo.notification_plans.append(
        {
            "id": "notification-old",
            "project_task_id": "task-1",
            "project_id": 7,
            "notification_type": "schedule_status",
            "intensity": "strong",
            "planned_at": "2026-07-05T09:00:00+09:00",
            "status": "sent",
            "metadata": {
                "task_title": "문서 정리",
                "due_at": "2026-07-05T09:00:00+09:00",
                "schedule_status": "overdue",
                "dedupe_key": "task-1:schedule_status:2026-07-05T09:00:00+09:00:overdue",
            },
        }
    )
    sent: list[str] = []

    result = dispatch_due_notifications(
        {"project_id": 7, "now": "2026-07-07T12:00:00+09:00"},
        repo=repo,
        send=lambda plan, message: sent.append(message),
    )

    assert result["status"] == "success"
    assert result["data"]["created_plan_count"] == 1
    assert result["data"]["dispatched_count"] == 1
    assert len(repo.notification_plans) == 2
    assert repo.notification_plans[1]["status"] == "sent"
    assert sent


def test_score_project_returns_member_scores() -> None:
    repo = FakeRepository(
        members=[{"id": "member-1", "display_name": "민수", "role": "backend"}],
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "API",
                "status": "done",
                "schedule_status": "on_time",
            }
        ],
        evidence=[
            {
                "project_id": 7,
                "member_id": "member-1",
                "source_type": "meeting",
                "summary": "API 구현",
            }
        ],
    )

    result = score_project({"project_id": 7}, repo=repo)

    assert result["status"] == "success"
    assert (
        result["data"]["scoring_run"]["policy_name"]
        == "default_project_contribution_v1"
    )
    assert result["data"]["member_scores"][0]["score"] == 100


def test_generate_final_report_contains_markdown_sections() -> None:
    repo = FakeRepository(
        members=[{"id": "member-1", "display_name": "민수", "role": "backend"}]
    )
    result = generate_final_report({"project_id": 7, "export_pdf": False}, repo=repo)

    assert result["status"] == "success"
    assert "# AI Agent 프로젝트 최종 보고서" in result["data"]["report_markdown"]
    assert "## 진행 현황" in result["data"]["report_markdown"]
    assert "## 팀원별 기여" in result["data"]["report_markdown"]


def test_generate_final_report_replaces_sensitive_names_and_exports_korean_pdf() -> None:
    repo = FakeRepository(
        members=[{"id": "member-1", "display_name": "김나영", "role": "lead"}]
    )

    result = generate_final_report(
        {"project_id": 7, "export_pdf": True, "output_dir": ".test-output"},
        repo=repo,
    )

    assert result["status"] in {"success", "partial"}
    assert "김나영" not in result["data"]["report_markdown"]
    assert "이서연" in result["data"]["report_markdown"]
    assert result["data"]["pdf_path"]


def test_generate_final_report_uses_llm_output_when_available() -> None:
    repo = FakeRepository()
    llm_report = "# AI 최종 보고서\n\n## 핵심 요약\n- LLM이 작성한 보고서"

    result = generate_final_report(
        {"project_id": 7, "export_pdf": False},
        repo=repo,
        llm=FakeLLMClient(text_response=llm_report),
    )

    assert result["status"] == "success"
    assert result["data"]["report_markdown"] == llm_report
    assert repo.reports[0]["report_markdown"] == llm_report
    assert not any(
        warning["code"] == "deterministic_fallback"
        for warning in result["warnings"]
    )

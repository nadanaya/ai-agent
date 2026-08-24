from __future__ import annotations

from ai_agent.orchestration import orchestrate_project
from ai_agent.db.fake import FakeRepository
from ai_agent.llm.fake import FakeLLMClient


def test_orchestrate_project_runs_specialist_agents_in_order() -> None:
    repo = FakeRepository(
        project={"id": 7, "project_id": "7", "name": "Orchestrated Project"},
        members=[{"id": "member-1", "display_name": "김나영", "role": "lead"}],
        tasks=[
            {
                "id": "task-1",
                "project_id": 7,
                "assignee_member_id": "member-1",
                "title": "보고서 정리",
                "status": "done",
                "schedule_status": "on_time",
            }
        ],
        evidence=[
            {
                "project_id": 7,
                "member_id": "member-1",
                "source_type": "meeting",
                "summary": "오케스트레이터 테스트 근거",
            }
        ],
    )

    result = orchestrate_project(
        {"project_id": 7},
        repo=repo,
        llm=FakeLLMClient(text_response="# 오케스트레이션 보고서"),
    )

    assert result["status"] == "success"
    data = result["data"]
    assert data["status"] == "success"
    assert [run["agent"] for run in data["runs"]] == [
        "schedule_notification",
        "contribution_tracking",
        "final_report",
    ]
    assert [run["responsibility"] for run in data["runs"]] == [
        "일정 관리 및 알림",
        "기여도 추적",
        "종료 리포트 작성",
    ]
    assert "schedule_notification" in data["orchestration_summary"]
    assert "contribution_tracking" in data["orchestration_summary"]
    assert "final_report" in data["orchestration_summary"]
    assert data["final_report_markdown"] == "# 오케스트레이션 보고서"

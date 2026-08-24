from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.llm.client import LLMClient
from ai_agent.meetings import summarize_meeting
from ai_agent.orchestration.schemas import AgentName, AgentRun, OrchestrationInput
from ai_agent.reporting import generate_final_report
from ai_agent.schedule import track_schedule
from ai_agent.scoring import score_project


DEFAULT_GOAL_AGENTS: dict[str, list[AgentName]] = {
    "complete_project": [
        "schedule_notification",
        "contribution_tracking",
        "final_report",
    ],
    "daily_check": ["schedule_notification"],
    "meeting_to_report": [
        "meeting_task",
        "schedule_notification",
        "contribution_tracking",
        "final_report",
    ],
}

AGENT_PROFILE: dict[str, dict[str, str]] = {
    "meeting_task": {"responsibility": "회의 요약 및 task 관리"},
    "meeting": {"responsibility": "회의 요약 및 task 관리"},
    "schedule_notification": {"responsibility": "일정 관리 및 알림"},
    "schedule": {"responsibility": "일정 관리 및 알림"},
    "contribution_tracking": {"responsibility": "기여도 추적"},
    "scoring": {"responsibility": "기여도 추적"},
    "final_report": {"responsibility": "종료 리포트 작성"},
    "reporting": {"responsibility": "종료 리포트 작성"},
}


def orchestrate_project(
    input: dict[str, Any],
    *,
    repo: AiAgentRepository | None = None,
    llm: LLMClient | None = None,
) -> dict[str, Any]:
    try:
        request = OrchestrationInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    active_repo = repo or PostgresRepository.from_env()
    agents = request.agents or DEFAULT_GOAL_AGENTS.get(
        request.goal, ["schedule", "scoring", "reporting"]
    )
    runs: list[AgentRun] = []
    final_report_markdown = None
    pdf_path = None

    for agent in agents:
        result = _run_agent(agent, request, active_repo, llm)
        profile = AGENT_PROFILE[agent]
        run = AgentRun(
            agent=agent,
            responsibility=profile["responsibility"],
            status=result.get("status", "failed"),
            summary=_summarize_result(agent, result),
            result=result,
        )
        runs.append(run)
        if result.get("status") == "failed" and not request.continue_on_error:
            return success(
                _build_output_data(
                    project_id=request.project_id,
                    goal=request.goal,
                    status="failed",
                    runs=runs,
                    final_report_markdown=final_report_markdown,
                    pdf_path=pdf_path,
                )
            )
        if agent in {"final_report", "reporting"} and result.get("status") in {"success", "partial"}:
            data = result.get("data") or {}
            final_report_markdown = data.get("report_markdown")
            pdf_path = data.get("pdf_path")

    status = "success" if all(run.status in {"success", "partial"} for run in runs) else "partial"
    return success(
        _build_output_data(
            project_id=request.project_id,
            goal=request.goal,
            status=status,
            runs=runs,
            final_report_markdown=final_report_markdown,
            pdf_path=pdf_path,
        )
    )


def _build_output_data(
    *,
    project_id: int | str,
    goal: str,
    status: str,
    runs: list[AgentRun],
    final_report_markdown: str | None,
    pdf_path: str | None,
) -> dict[str, Any]:
    data = {
        "project_id": project_id,
        "goal": goal,
        "status": status,
        "runs": [item.model_dump() for item in runs],
        "final_report_markdown": final_report_markdown,
        "pdf_path": pdf_path,
    }
    data["orchestration_summary"] = format_orchestration_summary(data)
    return data


def _run_agent(
    agent: AgentName,
    request: OrchestrationInput,
    repo: AiAgentRepository,
    llm: LLMClient | None,
) -> dict[str, Any]:
    if agent in {"meeting_task", "meeting"}:
        if not request.meeting:
            return failed("missing_meeting_input", "meeting input is required.")
        return summarize_meeting(
            {"project_id": request.project_id, **request.meeting},
            repo=repo,
            llm=llm,
        )
    if agent in {"schedule_notification", "schedule"}:
        return track_schedule({"project_id": request.project_id}, repo=repo)
    if agent in {"contribution_tracking", "scoring"}:
        return score_project({"project_id": request.project_id}, repo=repo)
    if agent in {"final_report", "reporting"}:
        return generate_final_report(
            {
                "project_id": request.project_id,
                "export_pdf": request.export_pdf,
                "output_dir": request.output_dir,
                "report_template": request.report_template,
            },
            repo=repo,
            llm=llm,
        )
    return failed("unknown_agent", f"Unknown agent: {agent}")


def _summarize_result(agent: AgentName, result: dict[str, Any]) -> str:
    if result.get("status") == "failed":
        errors = result.get("errors") or []
        if errors:
            return f"{agent} failed: {errors[0].get('message', '')}"
        return f"{agent} failed."
    data = result.get("data") or {}
    if agent in {"schedule_notification", "schedule"}:
        return (
            f"updated {len(data.get('updated_tasks') or [])} task(s), "
            f"planned {len(data.get('notification_plan') or [])} notification(s)"
        )
    if agent in {"contribution_tracking", "scoring"}:
        return f"scored {len(data.get('member_scores') or [])} member(s)"
    if agent in {"final_report", "reporting"}:
        return f"generated report {data.get('report_id')}"
    if agent in {"meeting_task", "meeting"}:
        return f"saved {data.get('saved_task_count', 0)} action item(s)"
    return f"{agent} completed"


def format_orchestration_summary(data: dict[str, Any]) -> str:
    lines = [
        "## 오케스트레이션 실행 내역",
        f"- 목표: {data.get('goal', '기록 없음')}",
        f"- 상태: {data.get('status', '기록 없음')}",
    ]
    for index, run in enumerate(data.get("runs") or [], start=1):
        lines.append(
            f"- {index}. `{run.get('agent')}` "
            f"({run.get('responsibility', '역할 미정')}): "
            f"{run.get('status')} - {run.get('summary')}"
        )
    return "\n".join(lines)

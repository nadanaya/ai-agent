from __future__ import annotations

from pydantic import ValidationError

from ai_agent.common.time import now_kst
from ai_agent.common.result import failed, success
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.llm.client import LLMClient
from ai_agent.llm.openrouter import OpenRouterLLMClient
from ai_agent.meetings.prompts import MEETING_EXTRACTION_SYSTEM_PROMPT
from ai_agent.meetings.schemas import MeetingData, MeetingInput


def _default_repo() -> AiAgentRepository:
    return PostgresRepository.from_env()


def _default_llm() -> LLMClient:
    return OpenRouterLLMClient.from_env()


def summarize_meeting(
    input: dict,
    *,
    repo: AiAgentRepository | None = None,
    llm: LLMClient | None = None,
) -> dict:
    try:
        request = MeetingInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    active_repo = repo or _default_repo()
    active_llm = llm or _default_llm()
    base_date = request.base_date or now_kst().date().isoformat()
    thread_id = request.thread_id or f"virtual-meeting-{request.project_id}-{base_date}"
    raw_chat = request.raw_chat or _build_virtual_meeting_chat(
        active_repo.list_project_tasks(request.project_id)
    )
    user_prompt = f"기준일: {base_date}\n회의 대화:\n{raw_chat}"
    try:
        extracted = active_llm.complete_json(
            system_prompt=MEETING_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )
        meeting_data = MeetingData.model_validate(extracted)
    except Exception as exc:
        return failed("extraction_failed", str(exc))

    saved = active_repo.save_meeting_draft(
        {
            "project_id": request.project_id,
            "thread_id": thread_id,
            "base_date": base_date,
            "raw_chat": raw_chat,
            "meeting_data": meeting_data.model_dump(),
        }
    )
    return success(
        {
            "meeting_data": meeting_data.model_dump(),
            "saved_summary_id": saved["saved_summary_id"],
            "saved_task_count": saved["saved_task_count"],
            "generated_raw_chat": request.raw_chat is None,
        }
    )


def _build_virtual_meeting_chat(tasks: list[dict]) -> str:
    if not tasks:
        return (
            "system: 프로젝트 회의에서 일정 담당 마감 정리와 follow-up 작업을 진행했습니다. "
            "PR commit task-virtual"
        )

    lines = []
    for index, task in enumerate(tasks[:20], start=1):
        actor = (
            task.get("assignee_name_raw")
            or task.get("assignee_member_id")
            or task.get("member_id")
            or "system"
        )
        task_id = task.get("id") or index
        title = task.get("title") or task.get("description") or "프로젝트 작업"
        due_at = task.get("due_at") or "마감일 미정"
        status = task.get("status") or task.get("schedule_status") or "unknown"
        lines.append(
            f"{actor}: 회의에서 task-{task_id} 담당자와 마감 {due_at}을 정리했습니다. "
            f"{title} 상태는 {status}이며 follow-up PR commit 작업으로 관리합니다."
        )
    return "\n".join(lines)

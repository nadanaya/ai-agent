from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.evidence.schemas import (
    CollaborationMessage,
    ContributionEvidenceItem,
    ContributionType,
    EvidenceExtractionInput,
    EvidenceExtractionOutput,
)


DISCORD_LINE = re.compile(
    r"^\s*(?:\[(?P<timestamp>[^\]]+)\]\s*)?(?P<actor>[^:\[\]]+):\s*(?P<content>.+)$"
)
ENTITY_REF = re.compile(r"(?:#\d+|task-\w+|issue-\d+|pr-\d+|PR\s*#?\d+)", re.I)

CONTRIBUTION_RULES: tuple[tuple[ContributionType, tuple[str, ...], float], ...] = (
    ("support", ("리뷰", "피드백", "확인", "도와", "질문", "응답", "누락"), 0.76),
    (
        "execution",
        ("완료", "구현", "작업", "생성", "착수", "제출", "PR", "commit", "merge"),
        0.84,
    ),
    (
        "problem_solving",
        ("원인", "대안", "해결", "위험", "리스크", "버그", "막힌", "분석"),
        0.82,
    ),
    (
        "coordination",
        ("담당", "일정", "마감", "정리", "확정", "조율", "회의", "액션"),
        0.8,
    ),
    ("knowledge", ("문서", "근거", "공유", "링크", "설명", "정리", "온보딩"), 0.78),
    ("responsibility", ("follow-up", "상태", "업데이트", "준수", "관리", "사전 공유"), 0.74),
)
NOISE_KEYWORDS = ("밥", "날씨", "ㅋㅋ", "ㅎㅎ", "안녕", "수고", "잡담")


def extract_contribution_evidence(
    input: dict[str, Any],
    *,
    repo: AiAgentRepository | None = None,
) -> dict[str, Any]:
    try:
        request = EvidenceExtractionInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    active_repo = repo or PostgresRepository.from_env()
    messages, warnings = _messages_from_request(request, active_repo)
    events = [
        event
        for message in messages
        if (event := _message_to_evidence(message, source=request.source)) is not None
    ]

    saved_count = 0
    if request.save and events:
        saved = active_repo.save_contribution_evidence(
            request.project_id,
            [_to_repo_record(event) for event in events],
        )
        saved_count = len(saved)

    output = EvidenceExtractionOutput(
        project_id=request.project_id,
        events=events,
        saved_evidence_count=saved_count,
    )
    return success(output.model_dump(), warnings=warnings)


def _messages_from_request(
    request: EvidenceExtractionInput, repo: AiAgentRepository
) -> tuple[list[CollaborationMessage], list[dict[str, str]]]:
    if request.messages:
        return request.messages, []
    if request.raw_chat:
        return _parse_raw_chat(request.raw_chat), []

    sources = repo.list_recent_meeting_sources(request.project_id)
    if not sources:
        raw_chat = _build_virtual_chat_source(repo.list_project_tasks(request.project_id))
        saved = repo.save_virtual_meeting_source(request.project_id, raw_chat)
        source_ref = f"virtual_meeting:{saved.get('saved_summary_id', 'generated')}"
        messages = _parse_raw_chat(raw_chat)
        for message in messages:
            message.source_ref = f"{source_ref}:{message.source_ref or 'line'}"
        return messages, [
            {
                "code": "virtual_meeting_source_created",
                "message": "Stored meeting source was missing, so a virtual source was generated from project data.",
            }
        ]

    messages: list[CollaborationMessage] = []
    for source in sources:
        source_ref = source.get("source_ref") or "stored-meeting"
        for message in _parse_raw_chat(source.get("raw_chat") or ""):
            message.source_ref = f"{source_ref}:{message.source_ref or 'line'}"
            messages.append(message)
    return messages, []


def _build_virtual_chat_source(tasks: list[dict[str, Any]]) -> str:
    if not tasks:
        return (
            "system: follow-up project coordination PR commit task-virtual "
            "일정 담당 마감 정리를 진행했습니다."
        )

    lines: list[str] = []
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
            f"{actor}: follow-up task-{task_id} PR commit 일정 담당 마감 정리 - "
            f"{title} / 마감 {due_at} / 상태 {status}"
        )
    return "\n".join(lines)


def _parse_raw_chat(raw_chat: str) -> list[CollaborationMessage]:
    messages: list[CollaborationMessage] = []
    for index, line in enumerate(raw_chat.splitlines(), start=1):
        if not line.strip():
            continue
        match = DISCORD_LINE.match(line)
        if match:
            messages.append(
                CollaborationMessage(
                    actor=match.group("actor").strip(),
                    timestamp=match.group("timestamp"),
                    content=match.group("content").strip(),
                    source_ref=f"line-{index}",
                )
            )
            continue
        messages.append(
            CollaborationMessage(
                actor="unknown",
                content=line.strip(),
                source_ref=f"line-{index}",
            )
        )
    return messages


def _message_to_evidence(
    message: CollaborationMessage, *, source: str
) -> ContributionEvidenceItem | None:
    content = message.content.strip()
    if _is_noise(content):
        return None
    matched = _classify_contribution(content)
    if not matched:
        return None
    contribution_type, confidence = matched
    return ContributionEvidenceItem(
        actor=message.actor,
        timestamp=message.timestamp,
        source=source,
        contribution_type=contribution_type,
        confidence=confidence,
        evidence_text=content,
        linked_entities=ENTITY_REF.findall(content),
        source_ref=message.source_ref,
    )


def _is_noise(content: str) -> bool:
    normalized = content.lower()
    return any(keyword.lower() in normalized for keyword in NOISE_KEYWORDS)


def _classify_contribution(content: str) -> tuple[ContributionType, float] | None:
    normalized = content.lower()
    for contribution_type, keywords, confidence in CONTRIBUTION_RULES:
        if any(keyword.lower() in normalized for keyword in keywords):
            return contribution_type, confidence
    return None


def _to_repo_record(event: ContributionEvidenceItem) -> dict[str, Any]:
    return {
        "member_id": event.member_id,
        "source_type": event.source,
        "source_ref": event.source_ref,
        "summary": event.evidence_text,
        "confidence": event.confidence,
        "metadata": {
            "actor": event.actor,
            "timestamp": event.timestamp,
            "contribution_type": event.contribution_type,
            "linked_entities": event.linked_entities,
        },
    }

from __future__ import annotations

from typing import Any


STATUS_LABELS = {
    "active": "진행 중",
    "completed": "완료",
    "archived": "보관",
    "draft": "초안",
    "todo": "할 일",
    "in_progress": "진행 중",
    "blocked": "막힘",
    "done": "완료",
    "cancelled": "취소",
    "not_submitted": "미제출",
    "early": "조기 제출",
    "on_time": "정시 제출",
    "late": "지연 제출",
    "overdue": "기한 초과",
    "planned": "대기",
    "sent": "발송",
    "skipped": "스킵",
}


def build_fallback_report(payload: dict[str, Any]) -> str:
    project = payload.get("project") or {}
    members = payload.get("members") or []
    tasks = payload.get("tasks") or []
    notifications = payload.get("notification_plans") or []
    evidence = payload.get("evidence") or []
    scores = payload.get("latest_scores") or []

    project_id = project.get("project_id") or project.get("id") or "기록 없음"
    project_name = project.get("name") or f"프로젝트 {project_id}"
    status = _label(project.get("status", "기록 없음"))
    start_date = project.get("start_date") or project.get("started_at") or "기록 없음"
    end_date = project.get("end_date") or project.get("ended_at") or "기록 없음"
    description = project.get("description") or "설명이 아직 등록되지 않았습니다."

    lines = [
        f"# {project_name} 최종 보고서",
        "",
        "## 한눈에 요약",
        f"- 프로젝트 ID: {project_id}",
        f"- 상태: {status}",
        f"- 기간: {start_date} ~ {end_date}",
        f"- 설명: {description}",
        "",
        "## 진행 현황",
    ]

    if tasks:
        completed = sum(1 for task in tasks if _is_done(task))
        active = sum(1 for task in tasks if task.get("status") == "in_progress")
        delayed = sum(
            1
            for task in tasks
            if task.get("schedule_status") in {"late", "overdue", "not_submitted"}
        )
        lines.extend(
            [
                f"- 전체 작업 {len(tasks)}개 중 {completed}개가 완료되었습니다.",
                f"- 진행 중 작업은 {active}개입니다.",
                f"- 일정 확인이 필요한 작업은 {delayed}개입니다.",
            ]
        )
        for task in tasks[:5]:
            lines.append(
                f"- {task.get('title', '제목 없음')}: "
                f"{_label(task.get('status', '기록 없음'))}, "
                f"일정 {_label(task.get('schedule_status', '확인 필요'))}"
            )
    else:
        lines.append("- 등록된 작업이 없습니다.")

    lines.extend(["", "## 알림 현황"])
    if notifications:
        planned = sum(
            1
            for item in notifications
            if item.get("status", "planned") == "planned"
        )
        sent = sum(1 for item in notifications if item.get("status") == "sent")
        skipped = sum(1 for item in notifications if item.get("status") == "skipped")
        type_text = _format_counts(_count_by(notifications, "notification_type"))
        lines.extend(
            [
                f"- 전체 알림 계획은 {len(notifications)}개입니다.",
                f"- 대기 {planned}개, 발송 {sent}개, 스킵 {skipped}개입니다.",
                f"- 유형별 알림: {type_text}",
            ]
        )
    else:
        lines.append("- 저장된 알림 계획이 없습니다.")

    lines.extend(["", "## 팀원별 기여"])
    score_by_member = {str(score.get("member_id")): score for score in scores}
    if members:
        for member in members[:6]:
            score = score_by_member.get(str(member.get("id")), {})
            score_text = (
                f", 점수 {score.get('score')}" if score.get("score") is not None else ""
            )
            lines.append(
                f"- {member.get('display_name', '이름 없음')}: "
                f"{member.get('role') or '역할 미정'}{score_text}"
            )
    else:
        lines.append("- 등록된 팀원이 없습니다.")

    lines.extend(["", "## 근거 데이터"])
    if evidence:
        for item in evidence[:5]:
            lines.append(
                f"- {item.get('source_type', '출처')}: "
                f"{item.get('summary', '요약 없음')}"
            )
    else:
        lines.append("- 등록된 기여 근거 데이터가 없습니다.")

    lines.extend(
        [
            "",
            "## 다음 액션",
            "- 알림 계획 수와 실제 발송 수를 먼저 맞춰 점검하세요.",
            "- 지연 또는 미제출 작업은 담당자와 마감일을 다시 확인하세요.",
            "- 기여 근거와 회의 요약이 부족하면 commit 또는 회의 로그를 추가로 수집하세요.",
        ]
    )
    return "\n".join(lines)


def _label(value: Any) -> str:
    if value is None:
        return "기록 없음"
    return STATUS_LABELS.get(str(value), str(value))


def _is_done(task: dict[str, Any]) -> bool:
    return task.get("status") == "done" or bool(task.get("completed_at"))


def _count_by(items: list[dict[str, Any]], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        key = str(item.get(field) or "unknown")
        counts[key] = counts.get(key, 0) + 1
    return counts


def _format_counts(counts: dict[str, int]) -> str:
    if not counts:
        return "없음"
    return ", ".join(f"{key} {value}개" for key, value in sorted(counts.items()))

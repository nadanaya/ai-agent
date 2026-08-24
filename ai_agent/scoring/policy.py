from __future__ import annotations

from collections import Counter
from typing import Any

POLICY_NAME = "default_project_contribution_v1"
POLICY_VERSION = "1.0"


def calculate_member_scores(
    *,
    members: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    warnings: list[dict[str, Any]] = []
    if not members:
        return [], [
            {
                "code": "no_members",
                "message": "프로젝트 멤버가 없어 점수를 계산할 수 없습니다.",
            }
        ]

    completed_tasks = [
        task
        for task in tasks
        if task.get("status") == "done" or task.get("completed_at")
    ]
    on_time_tasks = [
        task
        for task in completed_tasks
        if task.get("schedule_status") in {"early", "on_time"}
    ]
    completed_counts = Counter(
        str(task.get("assignee_member_id"))
        for task in completed_tasks
        if task.get("assignee_member_id")
    )
    on_time_counts = Counter(
        str(task.get("assignee_member_id"))
        for task in on_time_tasks
        if task.get("assignee_member_id")
    )
    evidence_counts = Counter(
        str(item.get("member_id")) for item in evidence if item.get("member_id")
    )

    if not tasks:
        warnings.append(
            {
                "code": "no_tasks",
                "message": "작업 데이터가 없어 작업 기반 점수는 0으로 처리했습니다.",
            }
        )
    if not evidence:
        warnings.append(
            {
                "code": "no_evidence",
                "message": "기여 근거 데이터가 없어 evidence share는 0으로 처리했습니다.",
            }
        )

    total_completed = sum(completed_counts.values())
    total_on_time = sum(on_time_counts.values())
    total_evidence = sum(evidence_counts.values())
    scores: list[dict[str, Any]] = []
    for member in members:
        member_id = str(member["id"])
        completed_share = (
            completed_counts[member_id] / total_completed if total_completed else 0.0
        )
        on_time_share = (
            on_time_counts[member_id] / total_on_time if total_on_time else 0.0
        )
        evidence_share = (
            evidence_counts[member_id] / total_evidence if total_evidence else 0.0
        )
        score = round(
            (0.50 * completed_share + 0.30 * on_time_share + 0.20 * evidence_share)
            * 100,
            2,
        )
        scores.append(
            {
                "member_id": member["id"],
                "member_name": member.get("display_name", "기록 없음"),
                "score": score,
                "completed_task_share": round(completed_share, 4),
                "on_time_task_share": round(on_time_share, 4),
                "evidence_share": round(evidence_share, 4),
                "rationale": {
                    "policy": POLICY_NAME,
                    "weights": {
                        "completed_task_share": 0.5,
                        "on_time_task_share": 0.3,
                        "evidence_share": 0.2,
                    },
                },
            }
        )
    return scores, warnings

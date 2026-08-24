from __future__ import annotations

from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.scoring.policy import POLICY_NAME, POLICY_VERSION, calculate_member_scores
from ai_agent.scoring.schemas import ScoringInput


def score_project(input: dict, *, repo: AiAgentRepository | None = None) -> dict:
    try:
        request = ScoringInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))
    if request.policy_name != POLICY_NAME:
        return failed(
            "unsupported_policy", f"Unsupported scoring policy: {request.policy_name}"
        )

    active_repo = repo or PostgresRepository.from_env()
    members = active_repo.list_project_members(request.project_id)
    tasks = active_repo.list_project_tasks(request.project_id)
    evidence = active_repo.list_contribution_evidence(request.project_id)
    scores, warnings = calculate_member_scores(
        members=members, tasks=tasks, evidence=evidence
    )
    if not scores:
        return failed(
            "insufficient_data",
            "프로젝트 멤버 데이터가 없어 기여도 산정을 완료할 수 없습니다.",
        )

    scoring_run = active_repo.save_scoring_run(
        {
            "project_id": request.project_id,
            "policy_name": POLICY_NAME,
            "policy_version": POLICY_VERSION,
            "status": "completed",
            "metadata": {"warnings": warnings},
        }
    )
    for score in scores:
        score["scoring_run_id"] = scoring_run["id"]
    saved_scores = active_repo.save_member_scores(request.project_id, scores)
    member_names = {str(member["id"]): member.get("display_name") for member in members}
    score_names = {str(score["member_id"]): score.get("member_name") for score in scores}
    for saved_score in saved_scores:
        member_id = str(saved_score.get("member_id"))
        saved_score["member_name"] = (
            member_names.get(member_id)
            or score_names.get(member_id)
            or f"member-{member_id}"
        )
    return success(
        {"scoring_run": scoring_run, "member_scores": saved_scores}, warnings
    )

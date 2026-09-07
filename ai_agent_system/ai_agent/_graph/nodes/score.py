from typing import Any


def _score_value(value: Any) -> float | None:
    if value is None or value == "":
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def score_node(state: dict[str, Any]) -> dict[str, Any]:
    payload = dict(state.get("payload", {}))

    proj = payload.get("project_info", {})
    total = max(proj.get("total_tasks", 1), 1)
    completed = proj.get("completed_tasks", 0)
    late = proj.get("late_tasks", 0)

    completion = completed / total * 100
    schedule = max(0, 100 - (late / total * 100))

    members = [dict(member) for member in payload.get("members", [])]

    def member_score(m: dict[str, Any]) -> float | None:
        detailed_scores = {
            key: _score_value(m.get(key))
            for key in ("completion_rate", "deadline_score", "activity_score", "peer_score")
        }
        has_detailed_scores = any(value is not None for value in detailed_scores.values())
        if not has_detailed_scores:
            return _score_value(m.get("contribution_score"))

        return (
            (detailed_scores["completion_rate"] or 0) * 0.4
            + (detailed_scores["deadline_score"] or 0) * 0.3
            + (detailed_scores["activity_score"] or 0) * 0.2
            + (detailed_scores["peer_score"] or 0) * 0.1
        )

    for m in members:
        score = member_score(m)
        m["contribution_score"] = round(score, 1) if score is not None else None

    scored_members = [
        m["contribution_score"]
        for m in members
        if m.get("contribution_score") is not None
    ]
    payload["members"] = members
    if scored_members:
        avg_contrib = sum(scored_members) / len(scored_members)
        payload["final_score"] = round(completion * 0.4 + schedule * 0.3 + avg_contrib * 0.3, 1)
    else:
        payload["final_score"] = round((completion * 0.4 + schedule * 0.3) / 0.7, 1)

    return {"payload": payload}

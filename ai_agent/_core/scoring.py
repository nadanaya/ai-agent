def compute_score(payload):
    proj = payload.get("project_info", {})
    total = proj.get("total_tasks", 1)
    completed = proj.get("completed_tasks", 0)
    late = proj.get("late_tasks", 0)
    completion = completed / total * 100
    schedule = max(0, 100 - (late / total * 100))
    members = payload.get("members", [])
    for m in members:
        m["contribution_score"] = (
            m.get("completion_rate", 0) * 0.4 +
            m.get("deadline_score", 0) * 0.3 +
            m.get("activity_score", 0) * 0.2 +
            m.get("peer_score", 0) * 0.1
        )
    avg = sum(m["contribution_score"] for m in members) / max(len(members), 1)
    payload["final_score"] = round(
        completion * 0.4 + schedule * 0.3 + avg * 0.3, 1
    )
    return payload

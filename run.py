import json
from pathlib import Path

from bot import run_audit_pipeline


def preview_report(payload):
    project = payload.get("project_info", {}).get("name", "Unknown")
    score = payload.get("final_score", 0)
    members = payload.get("members", [])

    lines = [
        f"# {project} Audit Preview",
        "",
        f"- Final score: {score}",
        f"- Member count: {len(members)}",
        "",
        "## Members",
    ]
    for member in members:
        lines.append(
            f"- {member['name']}: contribution_score={member.get('contribution_score', 0)}"
        )

    lines.extend(
        [
            "",
            "## Summary",
            "StateGraph executed successfully with the local preview generator.",
        ]
    )
    return "\n".join(lines)


sample_path = Path("data/sample_project.json")
result = run_audit_pipeline(
    sample_path.read_bytes(),
    "sample",
    report_generator=preview_report,
)

print("===== Audit Graph Result =====")
print(json.dumps(result["metadata"], ensure_ascii=False, indent=2))
print(result["filename"])
print(result["report"])

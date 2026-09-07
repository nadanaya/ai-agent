import json
from pathlib import Path

from ai_agent._discord.bot import run_audit_pipeline


def preview_report(payload: dict) -> str:
    source_payload = payload.get("payload", payload)
    project = source_payload.get("project_info", {}).get("name", "Unknown")
    score = source_payload.get("final_score", 0)
    members = source_payload.get("members", [])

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
            "LangGraph audit pipeline executed successfully with the local preview generator.",
        ]
    )
    return "\n".join(lines)


def main() -> None:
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


if __name__ == "__main__":
    main()

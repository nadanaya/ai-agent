from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import psycopg

from ai_agent import (
    configure_from_git_commits,
    dispatch_due_notifications,
    extract_contribution_evidence,
    generate_final_report,
    import_dev_events,
    orchestrate_project,
    score_project,
    summarize_meeting,
    track_schedule,
)
from ai_agent.common.config import get_settings

ROOT = Path(__file__).resolve().parents[2]
SQL_FILES = [
    ROOT / "sql" / "001_core_schema.sql",
    ROOT / "sql" / "002_meetings.sql",
    ROOT / "sql" / "003_schedule.sql",
    ROOT / "sql" / "004_scoring.sql",
    ROOT / "sql" / "005_reporting.sql",
]


def apply_sql() -> dict:
    database_url = get_settings().require_database_url()
    with (
        psycopg.connect(database_url) as conn,
        conn.transaction(),
        conn.cursor() as cur,
    ):
        for path in SQL_FILES:
            cur.execute(path.read_text(encoding="utf-8"))
    return {
        "status": "success",
        "data": {"applied_files": [str(path) for path in SQL_FILES]},
        "errors": [],
        "warnings": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ai_agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    summarize = subparsers.add_parser("summarize-meeting")
    summarize.add_argument("sample_json")
    evidence = subparsers.add_parser("extract-evidence")
    evidence.add_argument("sample_json")
    evidence.add_argument("--no-save", action="store_true")
    schedule = subparsers.add_parser("track-schedule")
    schedule.add_argument("project_id")
    dispatch = subparsers.add_parser("dispatch-notifications")
    dispatch.add_argument("project_id")
    dispatch.add_argument("--now")
    dispatch.add_argument("--limit", type=int, default=20)
    dev_events = subparsers.add_parser("import-dev-events")
    dev_events.add_argument("project_id")
    dev_events.add_argument(
        "--readme-url",
        default="https://raw.githubusercontent.com/brave-people/Dev-Event/master/README.md",
    )
    dev_events.add_argument("--markdown-file")
    dev_events.add_argument("--now")
    dev_events.add_argument("--limit", type=int, default=200)
    dev_events.add_argument("--include-past", action="store_true")
    dev_events.add_argument("--keep-existing-tasks", action="store_true")
    dev_events.add_argument("--no-notification-plans", action="store_true")
    dev_events.add_argument(
        "--notification-intensity",
        choices=["quiet", "normal", "strong"],
        default="strong",
    )
    git_commits = subparsers.add_parser("configure-from-git-commits")
    git_commits.add_argument("project_id")
    git_commits.add_argument("--repo-path", default=".")
    git_commits.add_argument("--git-log-file")
    git_commits.add_argument("--max-commits", type=int, default=50)
    git_commits.add_argument("--since")
    git_commits.add_argument("--no-meeting-summary", action="store_true")
    git_commits.add_argument("--no-evidence", action="store_true")
    git_commits.add_argument("--no-deadline-tasks", action="store_true")
    scoring = subparsers.add_parser("score-project")
    scoring.add_argument("project_id")
    report = subparsers.add_parser("generate-report")
    report.add_argument("project_id")
    report.add_argument("--export-pdf", action="store_true")
    report.add_argument("--output-dir")
    orchestrate = subparsers.add_parser("orchestrate-project")
    orchestrate.add_argument("project_id")
    orchestrate.add_argument("--goal", default="complete_project")
    orchestrate.add_argument("--agent", action="append", dest="agents")
    orchestrate.add_argument("--continue-on-error", action="store_true")
    orchestrate.add_argument("--export-pdf", action="store_true")
    orchestrate.add_argument("--output-dir")
    orchestrate.add_argument("--report-template-file")
    subparsers.add_parser("apply-sql")

    args = parser.parse_args(argv)
    if args.command == "summarize-meeting":
        result = summarize_meeting(
            json.loads(Path(args.sample_json).read_text(encoding="utf-8"))
        )
    elif args.command == "extract-evidence":
        payload = json.loads(Path(args.sample_json).read_text(encoding="utf-8"))
        if args.no_save:
            payload["save"] = False
        result = extract_contribution_evidence(payload)
    elif args.command == "track-schedule":
        result = track_schedule({"project_id": args.project_id})
    elif args.command == "dispatch-notifications":
        result = dispatch_due_notifications(
            {"project_id": args.project_id, "now": args.now, "limit": args.limit}
        )
    elif args.command == "import-dev-events":
        result = import_dev_events(
            {
                "project_id": args.project_id,
                "readme_url": args.readme_url,
                "markdown": Path(args.markdown_file).read_text(encoding="utf-8")
                if args.markdown_file
                else None,
                "now": args.now,
                "limit": args.limit,
                "include_past": args.include_past,
                "replace_existing_tasks": not args.keep_existing_tasks,
                "create_notification_plans": not args.no_notification_plans,
                "notification_intensity": args.notification_intensity,
            }
        )
    elif args.command == "configure-from-git-commits":
        result = configure_from_git_commits(
            {
                "project_id": args.project_id,
                "repo_path": args.repo_path,
                "git_log": Path(args.git_log_file).read_text(encoding="utf-8")
                if args.git_log_file
                else None,
                "max_commits": args.max_commits,
                "since": args.since,
                "save_meeting_summary": not args.no_meeting_summary,
                "save_contribution_evidence": not args.no_evidence,
                "create_deadline_tasks": not args.no_deadline_tasks,
            }
        )
    elif args.command == "score-project":
        result = score_project({"project_id": args.project_id})
    elif args.command == "generate-report":
        result = generate_final_report(
            {
                "project_id": args.project_id,
                "export_pdf": args.export_pdf,
                "output_dir": args.output_dir,
            }
        )
    elif args.command == "orchestrate-project":
        result = orchestrate_project(
            {
                "project_id": args.project_id,
                "goal": args.goal,
                "agents": args.agents or [],
                "continue_on_error": args.continue_on_error,
                "export_pdf": args.export_pdf,
                "output_dir": args.output_dir,
                "report_template": Path(args.report_template_file).read_text(
                    encoding="utf-8"
                )
                if args.report_template_file
                else None,
            }
        )
    else:
        result = apply_sql()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0 if result["status"] in {"success", "partial"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

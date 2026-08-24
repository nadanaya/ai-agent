"""Public workflow API for the ai_agent package."""

from __future__ import annotations

from ai_agent.dev_events import import_dev_events
from ai_agent.evidence import extract_contribution_evidence
from ai_agent.git_commits import configure_from_git_commits
from ai_agent.meetings import summarize_meeting
from ai_agent.orchestration import orchestrate_project
from ai_agent.reporting import generate_final_report
from ai_agent.schedule import dispatch_due_notifications, track_schedule
from ai_agent.scoring import score_project

__all__ = [
    "extract_contribution_evidence",
    "configure_from_git_commits",
    "import_dev_events",
    "summarize_meeting",
    "orchestrate_project",
    "track_schedule",
    "dispatch_due_notifications",
    "score_project",
    "generate_final_report",
]

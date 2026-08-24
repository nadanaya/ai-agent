from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


AgentName = Literal[
    "meeting_task",
    "schedule_notification",
    "contribution_tracking",
    "final_report",
    "meeting",
    "schedule",
    "scoring",
    "reporting",
]


class OrchestrationInput(BaseModel):
    project_id: int | str
    goal: str = "complete_project"
    agents: list[AgentName] = Field(default_factory=list)
    continue_on_error: bool = False
    export_pdf: bool = False
    output_dir: str | None = None
    report_template: str | None = None
    meeting: dict[str, Any] | None = None


class AgentRun(BaseModel):
    agent: AgentName
    responsibility: str
    status: str
    summary: str
    result: dict[str, Any]


class OrchestrationOutput(BaseModel):
    project_id: int | str
    goal: str
    status: str
    runs: list[AgentRun]
    final_report_markdown: str | None = None
    pdf_path: str | None = None

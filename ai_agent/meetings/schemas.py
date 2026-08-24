from __future__ import annotations

from pydantic import BaseModel, Field


class MeetingInput(BaseModel):
    project_id: int | str
    thread_id: str | None = None
    base_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    raw_chat: str | None = None


class ActionItem(BaseModel):
    assignee_name: str = Field(min_length=1)
    task_description: str = Field(min_length=1)
    deadline_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    rationale: str = Field(min_length=1)


class MeetingData(BaseModel):
    meeting_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    core_topic: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    action_items: list[ActionItem] = Field(default_factory=list)

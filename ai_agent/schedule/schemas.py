from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ScheduleInput(BaseModel):
    project_id: int | str
    now: str | None = None
    notification_intensity: Literal["quiet", "normal", "strong"] = "normal"
    include_lead_alerts: bool = True


class NotificationDispatchInput(BaseModel):
    project_id: int | str
    now: str | None = None
    limit: int = Field(default=20, gt=0, le=100)
    create_if_missing: bool = True

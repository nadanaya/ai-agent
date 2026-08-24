from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DevEventImportInput(BaseModel):
    project_id: int | str
    readme_url: str = (
        "https://raw.githubusercontent.com/brave-people/Dev-Event/master/README.md"
    )
    markdown: str | None = None
    now: str | None = None
    limit: int = Field(default=200, gt=0, le=1000)
    include_past: bool = False
    replace_existing_tasks: bool = True
    create_notification_plans: bool = True
    notification_intensity: Literal["quiet", "normal", "strong"] = "strong"

from __future__ import annotations

from pydantic import BaseModel

from ai_agent.scoring.policy import POLICY_NAME


class ScoringInput(BaseModel):
    project_id: int | str
    policy_name: str = POLICY_NAME

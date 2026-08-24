from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ContributionType = Literal[
    "execution",
    "problem_solving",
    "coordination",
    "knowledge",
    "support",
    "responsibility",
]


class CollaborationMessage(BaseModel):
    actor: str = Field(min_length=1)
    content: str = Field(min_length=1)
    timestamp: str | None = None
    source_ref: str | None = None


class ContributionEvidenceItem(BaseModel):
    actor: str = Field(min_length=1)
    timestamp: str | None = None
    source: str = Field(default="chat", min_length=1)
    contribution_type: ContributionType
    confidence: float = Field(ge=0, le=1)
    evidence_text: str = Field(min_length=1)
    linked_entities: list[str] = Field(default_factory=list)
    source_ref: str | None = None
    member_id: int | str | None = None


class EvidenceExtractionInput(BaseModel):
    project_id: int | str
    raw_chat: str | None = None
    messages: list[CollaborationMessage] = Field(default_factory=list)
    source: str = Field(default="chat", min_length=1)
    save: bool = True


class EvidenceExtractionOutput(BaseModel):
    project_id: int | str
    events: list[ContributionEvidenceItem]
    saved_evidence_count: int

from __future__ import annotations

from pydantic import BaseModel, Field


class GitCommitRecord(BaseModel):
    sha: str = Field(min_length=1)
    author: str = Field(min_length=1)
    committed_at: str | None = None
    message: str = Field(min_length=1)


class GitCommitConfigInput(BaseModel):
    project_id: int | str
    repo_path: str = "."
    commits: list[GitCommitRecord] = Field(default_factory=list)
    git_log: str | None = None
    max_commits: int = Field(default=50, gt=0, le=500)
    since: str | None = None
    save_meeting_summary: bool = True
    save_contribution_evidence: bool = True
    create_deadline_tasks: bool = True

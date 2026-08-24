from __future__ import annotations

import re
import subprocess
from datetime import date, datetime
from typing import Any

from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.common.time import KST, parse_datetime
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.evidence.workflow import extract_contribution_evidence
from ai_agent.git_commits.schemas import GitCommitConfigInput, GitCommitRecord

RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"
DEADLINE_RE = re.compile(
    r"(?:due|deadline|마감)\s*[:：]?\s*(?P<date>\d{4}-\d{2}-\d{2})(?:[ T](?P<time>\d{2}:\d{2}))?",
    re.I,
)
TASK_REF_RE = re.compile(r"(?:#\d+|task-\w+|issue-\d+|pr-\d+|PR\s*#?\d+)", re.I)


def configure_from_git_commits(
    input: dict[str, Any], *, repo: AiAgentRepository | None = None
) -> dict[str, Any]:
    try:
        request = GitCommitConfigInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    try:
        commits = _load_commits(request)
    except Exception as exc:
        return failed("git_commit_load_failed", str(exc))

    active_repo = repo or PostgresRepository.from_env()
    raw_chat = _commits_to_chat(commits)
    saved_summary = None
    saved_evidence_count = 0
    saved_tasks: list[dict[str, Any]] = []

    if request.save_meeting_summary:
        saved_summary = active_repo.save_meeting_draft(
            {
                "project_id": request.project_id,
                "thread_id": f"git-commits-{request.project_id}",
                "raw_chat": raw_chat,
                "meeting_data": _commits_to_meeting_data(commits),
            }
        )

    if request.save_contribution_evidence:
        evidence_result = extract_contribution_evidence(
            {
                "project_id": request.project_id,
                "raw_chat": raw_chat,
                "source": "git_commit",
            },
            repo=active_repo,
        )
        if evidence_result.get("status") == "failed":
            return evidence_result
        saved_evidence_count = (evidence_result.get("data") or {}).get(
            "saved_evidence_count", 0
        )

    deadline_tasks = _commits_to_deadline_tasks(commits)
    if request.create_deadline_tasks and deadline_tasks:
        saved_tasks = active_repo.save_project_tasks(request.project_id, deadline_tasks)

    return success(
        {
            "project_id": request.project_id,
            "commit_count": len(commits),
            "saved_summary": saved_summary,
            "saved_evidence_count": saved_evidence_count,
            "saved_task_count": len(saved_tasks),
            "saved_tasks": saved_tasks,
            "raw_chat": raw_chat,
        }
    )


def parse_git_log(log_text: str) -> list[GitCommitRecord]:
    commits: list[GitCommitRecord] = []
    for raw_record in log_text.split(RECORD_SEP):
        record = raw_record.strip()
        if not record:
            continue
        parts = record.split(FIELD_SEP)
        if len(parts) >= 4:
            sha, author, committed_at, subject = parts[:4]
            body = parts[4] if len(parts) > 4 else ""
            message = "\n".join(part for part in [subject, body] if part.strip())
        else:
            line = record.splitlines()[0]
            sha, author, committed_at, message = "unknown", "unknown", None, line
        commits.append(
            GitCommitRecord(
                sha=sha.strip(),
                author=author.strip() or "unknown",
                committed_at=committed_at.strip() or None,
                message=message.strip(),
            )
        )
    return commits


def _load_commits(request: GitCommitConfigInput) -> list[GitCommitRecord]:
    if request.commits:
        return request.commits
    if request.git_log:
        return parse_git_log(request.git_log)

    command = [
        "git",
        "-C",
        request.repo_path,
        "log",
        f"-n{request.max_commits}",
        "--date=iso-strict",
        f"--pretty=format:%H{FIELD_SEP}%an{FIELD_SEP}%aI{FIELD_SEP}%s{FIELD_SEP}%b{RECORD_SEP}",
    ]
    if request.since:
        command.insert(5, f"--since={request.since}")
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return parse_git_log(result.stdout)


def _commits_to_chat(commits: list[GitCommitRecord]) -> str:
    lines = []
    for commit in commits:
        first_line = commit.message.splitlines()[0].strip()
        refs = " ".join(TASK_REF_RE.findall(commit.message))
        ref_suffix = f" {refs}" if refs else ""
        timestamp = f"[{commit.committed_at}] " if commit.committed_at else ""
        lines.append(
            f"{timestamp}{commit.author}: commit {commit.sha[:12]} {first_line}{ref_suffix}"
        )
    return "\n".join(lines)


def _commits_to_meeting_data(commits: list[GitCommitRecord]) -> dict[str, Any]:
    meeting_date = _latest_commit_date(commits).isoformat()
    deadline_items = [_commit_to_action_item(commit) for commit in commits if _deadline(commit)]
    return {
        "meeting_date": meeting_date,
        "core_topic": "Git commit 기반 작업 진행 요약",
        "summary": _summary_text(commits),
        "action_items": [],
        "deadline_items": deadline_items,
    }


def _commits_to_deadline_tasks(commits: list[GitCommitRecord]) -> list[dict[str, Any]]:
    tasks = []
    for commit in commits:
        deadline = _deadline(commit)
        if deadline is None:
            continue
        first_line = commit.message.splitlines()[0].strip()
        tasks.append(
            {
                "title": first_line,
                "description": f"git commit {commit.sha}: {commit.message}",
                "status": "todo",
                "due_at": deadline.isoformat(),
                "metadata": {
                    "source": "git_commit",
                    "source_ref": f"git:{commit.sha}",
                    "author": commit.author,
                    "committed_at": commit.committed_at,
                },
            }
        )
    return tasks


def _commit_to_action_item(commit: GitCommitRecord) -> dict[str, Any]:
    deadline = _deadline(commit)
    return {
        "assignee_name": commit.author,
        "task_description": commit.message.splitlines()[0].strip(),
        "deadline_date": deadline.date().isoformat() if deadline else None,
        "rationale": f"git commit {commit.sha[:12]} 메시지에서 마감 정보를 감지했습니다.",
    }


def _deadline(commit: GitCommitRecord) -> datetime | None:
    match = DEADLINE_RE.search(commit.message)
    if not match:
        return None
    raw = match.group("date")
    time_part = match.group("time") or "23:59"
    return parse_datetime(f"{raw}T{time_part}:00+09:00")


def _latest_commit_date(commits: list[GitCommitRecord]) -> date:
    dates = [
        parse_datetime(commit.committed_at).date()
        for commit in commits
        if commit.committed_at
    ]
    return max(dates) if dates else datetime.now(tz=KST).date()


def _summary_text(commits: list[GitCommitRecord]) -> str:
    if not commits:
        return "분석할 git commit 메시지가 없습니다."
    authors = sorted({commit.author for commit in commits})
    return (
        f"총 {len(commits)}개의 git commit 메시지를 기준으로 "
        f"{', '.join(authors)}의 작업 진행, 기여 근거, 마감 태그를 정리했습니다."
    )

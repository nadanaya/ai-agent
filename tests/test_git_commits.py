from __future__ import annotations

from ai_agent.git_commits.workflow import configure_from_git_commits, parse_git_log
from ai_agent.db.fake import FakeRepository


def test_parse_git_log_reads_machine_format_records() -> None:
    log_text = (
        "abc123\x1fAlice\x1f2026-07-20T12:00:00+09:00\x1f"
        "implement reminder agent due: 2026-07-22\x1fbody\x1e"
    )

    commits = parse_git_log(log_text)

    assert len(commits) == 1
    assert commits[0].sha == "abc123"
    assert commits[0].author == "Alice"
    assert commits[0].message.startswith("implement reminder agent")


def test_configure_from_git_commits_saves_summary_evidence_and_deadline_task() -> None:
    repo = FakeRepository(tasks=[])

    result = configure_from_git_commits(
        {
            "project_id": 7,
            "commits": [
                {
                    "sha": "abc123def456",
                    "author": "Alice",
                    "committed_at": "2026-07-20T12:00:00+09:00",
                    "message": "implement reminder agent due: 2026-07-22",
                },
                {
                    "sha": "def456abc123",
                    "author": "Bob",
                    "committed_at": "2026-07-21T12:00:00+09:00",
                    "message": "document contribution scoring rules",
                },
            ],
        },
        repo=repo,
    )

    assert result["status"] == "success"
    assert result["data"]["commit_count"] == 2
    assert result["data"]["saved_summary"]["saved_summary_id"] == "summary-1"
    assert result["data"]["saved_evidence_count"] == 2
    assert result["data"]["saved_task_count"] == 1
    assert repo.tasks[0]["title"] == "implement reminder agent due: 2026-07-22"
    assert repo.tasks[0]["due_at"] == "2026-07-22T23:59:00+09:00"
    assert repo.evidence[0]["source_type"] == "git_commit"

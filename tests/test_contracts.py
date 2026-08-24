from __future__ import annotations

from pathlib import Path

from ai_agent.cli.main import SQL_FILES
from ai_agent.db.fake import FakeRepository
from ai_agent.llm.fake import FakeLLMClient


def test_fake_llm_json_contract() -> None:
    data = FakeLLMClient().complete_json(system_prompt="", user_prompt="")

    assert {"meeting_date", "core_topic", "summary", "action_items"} <= set(data)


def test_fake_repository_reporting_payload_contract() -> None:
    payload = FakeRepository().fetch_reporting_payload(1)

    assert {
        "project",
        "members",
        "tasks",
        "evidence",
        "latest_scores",
        "latest_scoring_run",
    } <= set(payload)


def test_cli_apply_sql_uses_canonical_order() -> None:
    assert [path.name for path in SQL_FILES] == [
        "001_core_schema.sql",
        "002_meetings.sql",
        "003_schedule.sql",
        "004_scoring.sql",
        "005_reporting.sql",
    ]


def test_sql_files_do_not_contain_invalid_citation_fragments() -> None:
    for path in Path("sql").glob("*.sql"):
        text = path.read_text(encoding="utf-8")
        assert "[cite:" not in text
        assert "YOUR_PROJECT_REF" not in text


def test_agent_guide_exists_and_mentions_public_api() -> None:
    guide = Path("skills/ai_agent-agent-guide/SKILL.md")
    text = guide.read_text(encoding="utf-8")

    assert guide.exists()
    assert "summarize_meeting" in text
    assert "Markdown" in text

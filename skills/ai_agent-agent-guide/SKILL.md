# ai_agent-agent-guide

Use this skill when an agent needs to run or validate the `ai_agent` Python package.

## Core Rules

- Use only the public Python API:
  - `ai_agent.summarize_meeting`
  - `ai_agent.track_schedule`
  - `ai_agent.score_project`
  - `ai_agent.generate_final_report`
- Public inputs and outputs are Python `dict` values.
- Do not call internal graph, node, repository, or SQL helper functions from harness code.
- Runtime persistence is PostgreSQL/Supabase through `SUPABASE_DB_URL`.
- Unit tests should use `FakeRepository` and `FakeLLMClient`.
- Discord bot runtime, slash commands, and Discord notifications are outside this package.
- Markdown is the canonical report output.
- PDF export is optional and should be requested with `export_pdf=True`.

## Python API Smoke Test

```python
from ai_agent.db.fake import FakeRepository
from ai_agent.llm.fake import FakeLLMClient
from ai_agent.meetings import summarize_meeting
from ai_agent.reporting import generate_final_report
from ai_agent.schedule import track_schedule
from ai_agent.scoring import score_project

repo = FakeRepository()
llm = FakeLLMClient()

summarize_meeting(
    {
        "project_id": 1,
        "thread_id": "thread-1",
        "base_date": "2026-07-05",
        "raw_chat": "다음 주까지 API 문서를 정리하자.",
    },
    repo=repo,
    llm=llm,
)
track_schedule({"project_id": 1}, repo=repo)
score_project({"project_id": 1}, repo=repo)
generate_final_report({"project_id": 1, "export_pdf": False}, repo=repo)
```

## CLI Smoke Test

```bash
uv run ai_agent summarize-meeting sample.json
uv run ai_agent track-schedule 1
uv run ai_agent score-project 1
uv run ai_agent generate-report 1
uv run ai_agent apply-sql
```

`apply-sql` requires `SUPABASE_DB_URL`. The default unit test path must not require `.env`, PostgreSQL/Supabase, or OpenRouter.

## Environment Checklist

- `SUPABASE_DB_URL` is a PostgreSQL connection string.
- `OPENROUTER_API_KEY` is required only for real LLM runtime calls.
- `OPENROUTER_BASE_URL` defaults to `https://openrouter.ai/api/v1`.
- `OPENROUTER_MODEL` is optional.
- Do not use `DISCORD_TOKEN`, `DISCORD_BOT_TOKEN`, or Supabase REST keys for this package runtime.

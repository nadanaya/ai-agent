# AI Agent Audit System

Discord and CLI based project audit agent that scores team project data, creates an AI-generated audit report, and exports PDF artifacts.

## Highlights

- LangGraph workflow for parsing, scoring, report generation, and artifact preparation
- Discord slash-command entry point for project audit requests
- Local preview command for testing the graph without calling an external LLM
- Supabase SQL scripts for project status and scoring data
- PDF report generation with audit metadata and report hash

## Tech Stack

| Area | Stack |
| --- | --- |
| Language | Python 3.11+ |
| Workflow | LangGraph |
| Bot | discord.py |
| Data | SQLite, Supabase SQL |
| Report | ReportLab |
| Quality | pytest, ruff |

## Project Structure

```text
ai_agent/
  _core/       scoring and analysis logic
  _graph/      LangGraph workflow and graph nodes
  _services/   database, LLM, PDF, and project-data services
  _discord/    Discord bot entry points
  _cli/        local preview command
data/          sample project payloads
sql/           Supabase schema and seed scripts
bot.py         legacy-compatible Discord launcher
run.py         local graph preview runner
```

## Getting Started

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
```

Create a `.env` file from `.env.template`, then set the required tokens and API keys.

Run the local preview:

```bash
python run.py
```

Run tests:

```bash
pytest
```

## Notes

Generated files such as `audit.db`, `audit_archive/`, and Python cache directories are intentionally excluded from git.

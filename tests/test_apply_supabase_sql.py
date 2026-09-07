from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "script" / "apply_supabase_sql.py"


def _load_script_module():
    spec = importlib.util.spec_from_file_location("apply_supabase_sql", SCRIPT_PATH)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_sql_files_are_applied_in_requested_order() -> None:
    module = _load_script_module()

    assert [path.name for path in module.SQL_FILES] == [
        "schedule_agent.sql",
        "scoring.sql",
    ]


def test_load_env_file_parses_simple_dotenv_values(tmp_path: Path) -> None:
    module = _load_script_module()
    env_path = tmp_path / ".env"
    env_path.write_text(
        "\n".join(
            [
                "# comment",
                "SUPABASE_DB_URL=postgresql://postgres.example/db?sslmode=require",
                "QUOTED='quoted value'",
                "EMPTY=",
            ]
        ),
        encoding="utf-8",
    )

    assert module.load_env_file(env_path) == {
        "SUPABASE_DB_URL": "postgresql://postgres.example/db?sslmode=require",
        "QUOTED": "quoted value",
        "EMPTY": "",
    }


def test_get_database_url_reads_supabase_db_url() -> None:
    module = _load_script_module()

    assert module.get_database_url(
        {"SUPABASE_DB_URL": "postgresql://postgres.example/db"}
    ) == "postgresql://postgres.example/db"


def test_get_database_url_accepts_migration_db_url_for_compatibility() -> None:
    module = _load_script_module()

    assert module.get_database_url(
        {"SUPABASE_MIGRATION_DB_URL": "postgresql://migrator.example/db"}
    ) == "postgresql://migrator.example/db"


def test_get_database_url_rejects_template_placeholders() -> None:
    module = _load_script_module()

    with pytest.raises(SystemExit) as exc:
        module.get_database_url(
            {
                "SUPABASE_DB_URL": (
                    "postgresql://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD"
                    "@aws-0-REGION.pooler.supabase.com:5432/postgres"
                )
            }
        )

    assert "template placeholder" in str(exc.value)


def test_get_database_url_escapes_raw_percent_in_password() -> None:
    module = _load_script_module()

    assert module.get_database_url(
        {"SUPABASE_DB_URL": "postgresql://postgres.example:abc%b.def@host/db"}
    ) == "postgresql://postgres.example:abc%25b.def@host/db"


def test_get_database_url_rejects_unescaped_percent_outside_password() -> None:
    module = _load_script_module()

    with pytest.raises(SystemExit) as exc:
        module.get_database_url({"SUPABASE_DB_URL": "postgresql://host/db?x=abc%z"})

    assert "unescaped '%'" in str(exc.value)


def test_get_database_url_requires_supabase_db_url() -> None:
    module = _load_script_module()

    with pytest.raises(SystemExit) as exc:
        module.get_database_url({})

    assert "SUPABASE_DB_URL is required" in str(exc.value)

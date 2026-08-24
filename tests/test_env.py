from __future__ import annotations

import pytest

from ai_agent.common.config import Settings
from ai_agent.common.exceptions import AiAgentConfigError


def test_settings_requires_database_url_only_when_used() -> None:
    settings = Settings()

    with pytest.raises(AiAgentConfigError):
        settings.require_database_url()


def test_settings_reads_explicit_database_url() -> None:
    settings = Settings(supabase_db_url="postgresql://example/db")

    assert settings.require_database_url() == "postgresql://example/db"


def test_settings_rejects_template_database_url() -> None:
    settings = Settings(
        supabase_db_url=(
            "postgresql://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD"
            "@aws-0-REGION.pooler.supabase.com:5432/postgres"
        )
    )

    with pytest.raises(AiAgentConfigError) as exc:
        settings.require_database_url()

    assert "template placeholder" in str(exc.value)


def test_settings_rejects_supabase_rest_url_as_database_url() -> None:
    settings = Settings(supabase_db_url="https://example.supabase.co")

    with pytest.raises(AiAgentConfigError) as exc:
        settings.require_database_url()

    assert "PostgreSQL connection string" in str(exc.value)


def test_settings_escapes_raw_percent_in_password() -> None:
    settings = Settings(
        supabase_db_url="postgresql://postgres.example:abc%b.def@host/db"
    )

    assert (
        settings.require_database_url()
        == "postgresql://postgres.example:abc%25b.def@host/db"
    )


def test_settings_rejects_unescaped_percent_outside_password() -> None:
    settings = Settings(supabase_db_url="postgresql://host/db?x=abc%z")

    with pytest.raises(AiAgentConfigError) as exc:
        settings.require_database_url()

    assert "unescaped '%'" in str(exc.value)

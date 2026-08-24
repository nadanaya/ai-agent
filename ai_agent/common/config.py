from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

from ai_agent.common.exceptions import AiAgentConfigError

PLACEHOLDER_PARTS = (
    "YOUR_PROJECT_REF",
    "YOUR_DB_PASSWORD",
    "REGION",
    "PROJECT_REF",
    "DB_PASSWORD",
)
INVALID_PERCENT_ENCODING = re.compile(r"%(?![0-9A-Fa-f]{2})")
POSTGRES_URL_PREFIXES = ("postgresql://", "postgres://")


def _escape_password_percent_chars(database_url: str) -> str:
    scheme_end = database_url.find("://")
    if scheme_end == -1:
        return database_url

    authority_start = scheme_end + 3
    authority_end = len(database_url)
    for separator in ("/", "?", "#"):
        index = database_url.find(separator, authority_start)
        if index != -1:
            authority_end = min(authority_end, index)

    authority = database_url[authority_start:authority_end]
    if "@" not in authority:
        return database_url

    userinfo, hostinfo = authority.rsplit("@", 1)
    if ":" not in userinfo:
        return database_url

    username, password = userinfo.split(":", 1)
    escaped_password = INVALID_PERCENT_ENCODING.sub("%25", password)
    if escaped_password == password:
        return database_url

    escaped_authority = f"{username}:{escaped_password}@{hostinfo}"
    return (
        database_url[:authority_start]
        + escaped_authority
        + database_url[authority_end:]
    )


@dataclass(frozen=True)
class Settings:
    supabase_db_url: str | None = None
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openai/gpt-4o-mini"
    report_output_dir: str | None = None

    def require_database_url(self) -> str:
        if not self.supabase_db_url:
            raise AiAgentConfigError(
                "SUPABASE_DB_URL is required for PostgreSQL runtime access."
            )
        if self.supabase_db_url.startswith(("http://", "https://")):
            raise AiAgentConfigError(
                "SUPABASE_DB_URL must be a PostgreSQL connection string, not the "
                "Supabase project REST URL. Use a value that starts with "
                "`postgresql://` or `postgres://`."
            )
        database_url = _escape_password_percent_chars(self.supabase_db_url)
        placeholders = [part for part in PLACEHOLDER_PARTS if part in database_url]
        if placeholders:
            raise AiAgentConfigError(
                "SUPABASE_DB_URL still contains template placeholder(s): "
                f"{', '.join(placeholders)}."
            )
        if INVALID_PERCENT_ENCODING.search(database_url):
            raise AiAgentConfigError(
                "SUPABASE_DB_URL contains an unescaped '%' character."
            )
        return database_url

    def require_openrouter_api_key(self) -> str:
        if not self.openrouter_api_key:
            raise AiAgentConfigError(
                "OPENROUTER_API_KEY is required for OpenRouter runtime calls."
            )
        return self.openrouter_api_key


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(override=False)
    return Settings(
        supabase_db_url=os.environ.get("SUPABASE_DB_URL"),
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY"),
        openrouter_base_url=os.environ.get(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
        ),
        openrouter_model=os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
        report_output_dir=os.environ.get("AI_AGENT_REPORT_OUTPUT_DIR"),
    )

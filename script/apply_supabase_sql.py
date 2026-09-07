from __future__ import annotations

import os
import re
from pathlib import Path

import psycopg


ROOT = Path(__file__).resolve().parents[1]
ENV_PATHS = (
    ROOT / ".env",
    ROOT / "ai_agent_system" / ".env",
)
SQL_FILES = [
    ROOT / "sql" / "schedule_agent.sql",
    ROOT / "sql" / "scoring.sql",
]
PLACEHOLDER_PARTS = (
    "YOUR_PROJECT_REF",
    "YOUR_DB_PASSWORD",
    "REGION",
    "PROJECT_REF",
    "DB_PASSWORD",
)
INVALID_PERCENT_ENCODING = re.compile(r"%(?![0-9A-Fa-f]{2})")


def escape_password_percent_chars(database_url: str) -> str:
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


def load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def get_database_url(env: dict[str, str]) -> str:
    database_url = (
        env.get("SUPABASE_DB_URL")
        or os.environ.get("SUPABASE_DB_URL")
        or env.get("SUPABASE_MIGRATION_DB_URL")
        or os.environ.get("SUPABASE_MIGRATION_DB_URL")
    )
    if database_url:
        database_url = escape_password_percent_chars(database_url)
        placeholders = [part for part in PLACEHOLDER_PARTS if part in database_url]
        if placeholders:
            raise SystemExit(
                "SUPABASE_DB_URL still contains template placeholder(s): "
                f"{', '.join(placeholders)}. Copy the real database URI from "
                "the Supabase Connect panel before applying SQL."
            )
        if INVALID_PERCENT_ENCODING.search(database_url):
            raise SystemExit(
                "SUPABASE_DB_URL contains an unescaped '%' character. "
                "Percent-encode special characters before applying SQL."
            )
        return database_url

    raise SystemExit(
        "SUPABASE_DB_URL is required in .env or the shell environment. "
        "Use the Supabase PostgreSQL connection string with sslmode=require."
    )


def apply_sql_files(database_url: str, sql_files: list[Path]) -> None:
    missing = [path for path in sql_files if not path.exists()]
    if missing:
        missing_list = ", ".join(str(path.relative_to(ROOT)) for path in missing)
        raise SystemExit(f"Missing SQL file(s): {missing_list}")

    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                for path in sql_files:
                    print(f"Applying {path.relative_to(ROOT)}...")
                    cur.execute(path.read_text(encoding="utf-8"))

    print("SQL files applied successfully.")


def main() -> int:
    env: dict[str, str] = {}
    for env_path in ENV_PATHS:
        for key, value in load_env_file(env_path).items():
            env.setdefault(key, value)
    database_url = get_database_url(env)
    apply_sql_files(database_url, SQL_FILES)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

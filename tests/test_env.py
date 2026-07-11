from __future__ import annotations

from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest
from dotenv import dotenv_values, load_dotenv


ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
SUPABASE_PUBLISHABLE_KEY_NAMES = ("SUPABASE_PUBLISHABLE_KEY", "SUPABASE_API_KEY")


def _load_required_env() -> dict[str, str]:
    if not ENV_PATH.exists():
        pytest.fail(".env file is required for Supabase integration tests")

    load_dotenv(ENV_PATH, override=True)
    values = dotenv_values(ENV_PATH)
    missing = ["SUPABASE_URL"] if not values.get("SUPABASE_URL") else []
    publishable_key = next(
        (str(values[key]) for key in SUPABASE_PUBLISHABLE_KEY_NAMES if values.get(key)),
        "",
    )
    if not publishable_key:
        missing.append("SUPABASE_PUBLISHABLE_KEY or SUPABASE_API_KEY")
    if missing:
        pytest.fail(f".env is missing required keys: {', '.join(missing)}")

    env = {
        "SUPABASE_URL": str(values["SUPABASE_URL"]),
        "SUPABASE_PUBLISHABLE_KEY": publishable_key,
    }
    if "YOUR_PROJECT_REF" in env["SUPABASE_URL"]:
        pytest.fail("SUPABASE_URL still contains the template project ref")
    return env


def test_env_loads_supabase_config() -> None:
    env = _load_required_env()

    assert env["SUPABASE_URL"].startswith("https://")
    assert env["SUPABASE_URL"].endswith(".supabase.co")
    assert env["SUPABASE_PUBLISHABLE_KEY"].startswith(("sb_publishable_", "eyJ"))


def test_supabase_auth_api_accepts_configured_key() -> None:
    env = _load_required_env()
    headers = {
        "Accept": "application/json",
        "apikey": env["SUPABASE_PUBLISHABLE_KEY"],
    }
    if env["SUPABASE_PUBLISHABLE_KEY"].startswith("eyJ"):
        headers["Authorization"] = f"Bearer {env['SUPABASE_PUBLISHABLE_KEY']}"

    request = Request(
        f"{env['SUPABASE_URL'].rstrip('/')}/auth/v1/settings",
        headers=headers,
    )

    try:
        with urlopen(request, timeout=10) as response:
            assert 200 <= response.status < 300
    except HTTPError as exc:
        pytest.fail(
            "Supabase Auth API rejected the configured key with "
            f"HTTP {exc.code}; check that SUPABASE_URL and "
            "SUPABASE_API_KEY belong to the same project and that "
            "the key is a publishable or legacy anon key"
        )
    except URLError as exc:
        pytest.fail(f"Could not connect to Supabase REST API: {exc.reason}")

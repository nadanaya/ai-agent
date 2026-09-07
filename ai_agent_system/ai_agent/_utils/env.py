import os
from pathlib import Path

from dotenv import dotenv_values


PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = PACKAGE_ROOT.parent
ENV_FILES = (
    PROJECT_ROOT / ".env",
    PACKAGE_ROOT / ".env",
    PROJECT_ROOT / ".env.openrouter",
    PACKAGE_ROOT / ".env.openrouter",
    PACKAGE_ROOT / "ai_agent" / "_secrets" / ".env.openrouter",
)


def load_env() -> os._Environ[str]:
    for env_file in ENV_FILES:
        if env_file.exists():
            for key, value in dotenv_values(env_file).items():
                if value and not os.environ.get(key):
                    os.environ[key] = value
    return os.environ

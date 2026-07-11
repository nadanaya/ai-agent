import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[2]
ENV_FILES = (
    ROOT_DIR / ".env",
    ROOT_DIR / ".env.openrouter",
    ROOT_DIR / "ai_agent" / "_secrets" / ".env.openrouter",
)


def load_env() -> os._Environ[str]:
    for env_file in ENV_FILES:
        if env_file.exists():
            load_dotenv(env_file, override=False)
    return os.environ

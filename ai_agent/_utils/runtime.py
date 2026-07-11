import sys
import warnings


SUPPORTED_MIN = (3, 11)
SUPPORTED_MAX_EXCLUSIVE = (3, 14)
RECOMMENDED_PYTHON = "3.12"


def configure_runtime() -> None:
    version = sys.version_info[:2]

    if version >= SUPPORTED_MAX_EXCLUSIVE:
        warnings.filterwarnings(
            "ignore",
            message="Core Pydantic V1 functionality isn't compatible with Python 3.14 or greater\\.",
            category=UserWarning,
            module=r"langchain_core\.utils\.pydantic",
        )


def is_supported_runtime() -> bool:
    version = sys.version_info[:2]
    return SUPPORTED_MIN <= version < SUPPORTED_MAX_EXCLUSIVE

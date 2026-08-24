from __future__ import annotations

from typing import Any


NAME_REPLACEMENTS = {
    "김나영": "이서연",
}


def replace_sensitive_names(value: Any) -> Any:
    if isinstance(value, str):
        for original, replacement in NAME_REPLACEMENTS.items():
            value = value.replace(original, replacement)
        return value
    if isinstance(value, list):
        return [replace_sensitive_names(item) for item in value]
    if isinstance(value, tuple):
        return tuple(replace_sensitive_names(item) for item in value)
    if isinstance(value, dict):
        return {
            key: replace_sensitive_names(item)
            for key, item in value.items()
        }
    return value

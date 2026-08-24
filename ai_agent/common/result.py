from __future__ import annotations

from typing import Any


def success(
    data: dict[str, Any] | None = None, warnings: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {
        "status": "success",
        "data": data or {},
        "errors": [],
        "warnings": warnings or [],
    }


def failed(
    code: str, message: str, data: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "status": "failed",
        "data": data or {},
        "errors": [{"code": code, "message": message}],
        "warnings": [],
    }


def partial(
    data: dict[str, Any] | None = None,
    warnings: list[dict[str, Any]] | None = None,
    errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "status": "partial",
        "data": data or {},
        "errors": errors or [],
        "warnings": warnings or [],
    }

from typing import Any


def _score_value(value: Any) -> float | None:
    if value is None or value == "":
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def responsibility_node(state: dict[str, Any]) -> dict[str, Any]:
    members = state.get("payload", {}).get("members", [])

    low_performers = [
        m.get("name")
        for m in members
        if (score := _score_value(m.get("contribution_score"))) is not None and score < 60
    ]

    return {"responsibility": {"low_performers": [name for name in low_performers if name]}}

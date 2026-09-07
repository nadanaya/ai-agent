from typing import Any


def risk_node(state: dict[str, Any]) -> dict[str, Any]:
    payload = state.get("payload", {})
    risks = payload.get("risk_logs", [])

    return {
        "risk_analysis": {
            "risk_count": len(risks),
            "summary": ", ".join(risks) if isinstance(risks, list) else str(risks),
        }
    }

import json
import os

import requests

from ai_agent._utils.env import load_env


SYSTEM_PROMPT = (
    "You are an expert project audit analyst. "
    "Write a concise Markdown audit report grounded only in the provided data."
)

load_env()


def _report_prompt(data: dict) -> str:
    return (
        "Create a project audit report from the following payload.\n\n"
        f"{json.dumps(data, ensure_ascii=False, indent=2)}\n\n"
        "Requirements:\n"
        "- Return Markdown\n"
        "- Be specific and evidence-based\n"
        "- Avoid emotional language"
    )


def _generate_with_openrouter(data: dict) -> str:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set.")

    model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _report_prompt(data)},
            ],
            "temperature": 0.4,
        },
        timeout=600,
    )
    response.raise_for_status()

    body = response.json()
    choices = body.get("choices", [])
    if not choices:
        raise RuntimeError(f"OpenRouter returned no choices: {body}")

    content = choices[0].get("message", {}).get("content", "").strip()
    if not content:
        raise RuntimeError(f"OpenRouter returned an empty response: {body}")

    return content


def _generate_with_gemini(data: dict) -> str:
    raise NotImplementedError(
        "Gemini generation is currently disabled. Configure OPENROUTER_API_KEY instead."
    )


def _generate_fallback_report(data: dict) -> str:
    payload = data.get("payload", {})
    analysis = data.get("analysis", {})
    project = payload.get("project_info", {})
    members = payload.get("members", [])
    contribution_events = payload.get("contribution_events", [])
    risks = payload.get("risk_logs", [])
    responsibility = analysis.get("responsibility", {})

    lines = [
        "# Project Audit Report",
        "",
        "## Project Summary",
        f"- Project: {project.get('name') or 'Unknown'}",
        f"- Period: {project.get('start_date') or 'N/A'} to {project.get('end_date') or 'N/A'}",
        f"- Final score: {payload.get('final_score', 0)}",
        f"- Tasks: {project.get('completed_tasks', 0)} / {project.get('total_tasks', 0)} completed",
        f"- Late tasks: {project.get('late_tasks', 0)}",
        "",
        "## Member Contributions",
    ]

    if members:
        for member in members:
            lines.append(
                "- "
                f"{member.get('name', 'Unknown')} ({member.get('role', 'N/A')}): "
                f"{member.get('contribution_score', 0)}"
            )
    else:
        lines.append("- No member data found.")

    if contribution_events:
        lines.extend(["", "## Contribution Evidence"])
        for event in contribution_events:
            lines.append(
                "- "
                f"{event.get('summary') or event.get('name', 'Unknown contribution')} "
                f"({event.get('activity_type') or event.get('role', 'N/A')}, "
                f"confidence {event.get('contribution_score', 0)})"
            )

    lines.extend(["", "## Risks"])
    if risks:
        lines.extend(f"- {risk}" for risk in risks)
    else:
        lines.append("- No risk logs found.")

    low_performers = responsibility.get("low_performers", [])
    lines.extend(["", "## Responsibility Review"])
    if low_performers:
        lines.append(f"- Members below contribution threshold: {', '.join(low_performers)}")
    else:
        lines.append("- No members are below the contribution threshold.")

    return "\n".join(lines)


def generate_report(data: dict) -> dict:  # 반환 타입을 dict로 변경
    if os.getenv("OPENROUTER_API_KEY"):
        content = _generate_with_openrouter(data)
    else:
        content = _generate_fallback_report(data)

    # GraphState의 'report' 키에 마크다운 텍스트를 매핑하여 dict로 반환
    return {"report": content}

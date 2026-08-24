from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

import requests
from pydantic import ValidationError

from ai_agent.common.result import failed, success
from ai_agent.common.time import KST, parse_datetime
from ai_agent.db.postgres import PostgresRepository
from ai_agent.db.repository import AiAgentRepository
from ai_agent.dev_events.schemas import DevEventImportInput
from ai_agent.schedule.workflow import track_schedule

DEV_EVENT_SOURCE = "brave-people/Dev-Event"
SECTION_RE = re.compile(r"##\s+`(?P<year>\d{2})년\s+(?P<month>\d{2})월`")
EVENT_RE = re.compile(
    r"-\s+__\[(?P<title>.+?)\]\((?P<url>.+?)\)__\s+"
    r"(?P<body>.*?)(?=\s+-\s+__\[|\s+##\s+`|$)",
    re.DOTALL,
)
FIELD_RE = re.compile(
    r"-\s+(?P<name>분류|주최|접수|일시):\s*"
    r"(?P<value>.*?)(?=\s+-\s+(?:분류|주최|접수|일시):|$)"
)
DATE_RE = re.compile(
    r"(?P<month>\d{1,2})\.\s*(?P<day>\d{1,2})"
    r"(?:\([^)]*\))?(?:\s+(?P<hour>\d{1,2}):(?P<minute>\d{2}))?"
)
END_TIME_RE = re.compile(r"~\s*(?P<hour>\d{1,2}):(?P<minute>\d{2})")


def import_dev_events(
    input: dict[str, Any], *, repo: AiAgentRepository | None = None
) -> dict[str, Any]:
    try:
        request = DevEventImportInput.model_validate(input)
    except ValidationError as exc:
        return failed("validation_failed", str(exc))

    now = parse_datetime(request.now)
    markdown = (
        request.markdown
        if request.markdown is not None
        else _fetch_markdown(request.readme_url)
    )
    events = parse_dev_event_markdown(markdown)
    if not request.include_past:
        events = [event for event in events if parse_datetime(event["due_at"]) >= now]
    events = events[: request.limit]
    tasks = [_event_to_task(event) for event in events]

    active_repo = repo or PostgresRepository.from_env()
    cancelled_task_count = 0
    if request.replace_existing_tasks:
        cancelled_task_count = active_repo.cancel_project_tasks_except_source(
            request.project_id,
            DEV_EVENT_SOURCE,
        )
    saved_tasks = active_repo.save_project_tasks(request.project_id, tasks)

    notification_plan = []
    if request.create_notification_plans:
        scheduled = track_schedule(
            {
                "project_id": request.project_id,
                "now": now.isoformat(),
                "notification_intensity": request.notification_intensity,
            },
            repo=active_repo,
        )
        if scheduled.get("status") == "failed":
            return scheduled
        notification_plan = (scheduled.get("data") or {}).get("notification_plan") or []

    return success(
        {
            "project_id": request.project_id,
            "source_url": request.readme_url,
            "source": DEV_EVENT_SOURCE,
            "imported_event_count": len(events),
            "saved_task_count": len(saved_tasks),
            "cancelled_task_count": cancelled_task_count,
            "notification_plan_count": len(notification_plan),
            "events": events,
            "saved_tasks": saved_tasks,
            "notification_plan": notification_plan,
        }
    )


def parse_dev_event_markdown(markdown: str) -> list[dict[str, Any]]:
    normalized = " ".join(line.strip() for line in markdown.splitlines() if line.strip())
    normalized = normalized.split("----------------", 1)[0]
    normalized = normalized.split("## 지난 행사", 1)[0]
    sections = list(SECTION_RE.finditer(normalized))
    events: list[dict[str, Any]] = []
    for index, section in enumerate(sections):
        section_start = section.end()
        section_end = (
            sections[index + 1].start() if index + 1 < len(sections) else len(normalized)
        )
        section_body = normalized[section_start:section_end]
        year = 2000 + int(section.group("year"))
        section_month = int(section.group("month"))
        for match in EVENT_RE.finditer(section_body):
            fields = _parse_fields(match.group("body"))
            deadline_source = fields.get("접수") or fields.get("일시")
            if not deadline_source:
                continue
            due_at = _parse_deadline(
                deadline_source,
                year=year,
                section_month=section_month,
            )
            if due_at is None:
                continue
            title = _clean_text(match.group("title"))
            url = match.group("url").strip()
            source_ref = _source_ref(title, url, due_at.isoformat())
            events.append(
                {
                    "title": title,
                    "url": url,
                    "category": fields.get("분류"),
                    "host": fields.get("주최"),
                    "deadline_kind": "registration" if "접수" in fields else "event",
                    "deadline_text": deadline_source,
                    "due_at": due_at.isoformat(),
                    "source_ref": source_ref,
                }
            )
    return events


def _fetch_markdown(url: str) -> str:
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return response.text


def _parse_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for match in FIELD_RE.finditer(body.strip()):
        fields[match.group("name")] = _clean_text(match.group("value"))
    return fields


def _parse_deadline(value: str, *, year: int, section_month: int) -> datetime | None:
    dates = list(DATE_RE.finditer(value))
    if not dates:
        return None
    end = dates[-1]
    month = int(end.group("month") or section_month)
    day = int(end.group("day"))
    end_time = END_TIME_RE.search(value)
    hour = int((end_time.group("hour") if end_time else end.group("hour")) or 23)
    minute = int((end_time.group("minute") if end_time else end.group("minute")) or 59)
    return datetime(year, month, day, hour, minute, tzinfo=KST)


def _event_to_task(event: dict[str, Any]) -> dict[str, Any]:
    host = event.get("host") or "주최 미정"
    category = event.get("category") or "분류 미정"
    return {
        "title": event["title"],
        "description": f"{host} / {category} / {event['url']}",
        "status": "todo",
        "due_at": event["due_at"],
        "metadata": {
            "source": DEV_EVENT_SOURCE,
            "source_ref": event["source_ref"],
            "source_url": event["url"],
            "deadline_kind": event["deadline_kind"],
            "deadline_text": event["deadline_text"],
            "host": host,
            "category": category,
        },
    }


def _source_ref(title: str, url: str, due_at: str) -> str:
    digest = hashlib.sha1(f"{title}|{url}|{due_at}".encode("utf-8")).hexdigest()[:12]
    return f"dev-event:{digest}"


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()

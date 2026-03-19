import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import discord
import requests
from discord.ext import commands
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from graph.report_graph import build_audit_graph


SYSTEM_PROMPT = """
당신은 프로젝트 종료 감사를 수행하는 전문 감사관입니다.

목표
- 프로젝트 종료 감사 보고서를 작성
- 객관적인 데이터 기반으로 분석
- 감정적인 표현은 지양

구성
1. 프로젝트 개요
2. 구성원 분석
3. 리스크 분석
4. 책임 구간
5. 최종 판정

출력은 Markdown 형식
"""


USER_PROMPT_TEMPLATE = """
다음 프로젝트 데이터를 바탕으로 감사 보고서를 작성하라.

[PROJECT DATA]
{data}
"""


def load_env() -> None:
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ[key.strip()] = value.strip()


load_env()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")


def generate_report(payload: dict[str, Any]) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    prompt = USER_PROMPT_TEMPLATE.format(
        data=json.dumps(payload, ensure_ascii=False, indent=2)
    )

    response = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        params={"key": GEMINI_API_KEY},
        json={
            "system_instruction": {
                "parts": [{"text": SYSTEM_PROMPT}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": 0.4,
            },
        },
        timeout=600,
    )
    response.raise_for_status()

    body = response.json()
    candidates = body.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {body}")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise RuntimeError(f"Gemini returned an empty response: {body}")

    return text


def calculate_contribution(member: dict[str, Any]) -> float:
    return round(
        member.get("completion_rate", 0) * 0.4
        + member.get("deadline_score", 0) * 0.3
        + member.get("activity_score", 0) * 0.2
        + member.get("peer_score", 0) * 0.1,
        1,
    )


def compute_score(payload: dict[str, Any]) -> dict[str, Any]:
    project_info = payload.get("project_info", {})

    total_tasks = max(project_info.get("total_tasks", 1), 1)
    completed_tasks = project_info.get("completed_tasks", 0)
    late_tasks = project_info.get("late_tasks", 0)

    completion = completed_tasks / total_tasks * 100
    schedule = max(0, 100 - (late_tasks / total_tasks * 100))

    members = payload.get("members", [])
    for member in members:
        member["contribution_score"] = calculate_contribution(member)

    average_contribution = sum(
        member.get("contribution_score", 0) for member in members
    ) / max(len(members), 1)

    final_score = completion * 0.4 + schedule * 0.3 + average_contribution * 0.3
    payload["final_score"] = round(final_score, 1)
    return payload


def init_db() -> None:
    conn = sqlite3.connect("audit.db")
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS audits(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT,
            score REAL,
            hash TEXT,
            file_path TEXT,
            created_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def save_audit(project: str, score: float, hash_value: str, path: str) -> None:
    conn = sqlite3.connect("audit.db")
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO audits(project_name, score, hash, file_path, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (project, score, hash_value, path, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def generate_pdf(report: str, metadata: dict[str, Any], filename: str) -> None:
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Project Audit Report", styles["Heading1"]),
        Spacer(1, 20),
        Table(
            [
                ["Project", metadata["project"]],
                ["Score", str(metadata["score"])],
                ["Hash", metadata["hash"]],
                ["Generated", datetime.now().strftime("%Y-%m-%d %H:%M")],
            ],
            colWidths=[2 * inch, 4 * inch],
        ),
        Spacer(1, 20),
    ]

    for line in report.splitlines():
        clean_line = line.replace("#", "").replace("- ", "• ")
        if clean_line.strip():
            story.append(Paragraph(clean_line, styles["Normal"]))

    doc = SimpleDocTemplate(filename, pagesize=letter)
    doc.build(story)


def archive_path() -> Path:
    now = datetime.now()
    path = Path("audit_archive") / str(now.year) / f"{now.month:02d}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_runtime_graph(report_generator=None):
    return build_audit_graph(
        compute_score=compute_score,
        generate_report=report_generator or generate_report,
        archive_path=archive_path,
    )


audit_graph = build_runtime_graph()


def run_audit_pipeline(
    file_bytes: bytes,
    audit_id: int | str,
    report_generator=None,
) -> dict[str, Any]:
    graph = audit_graph if report_generator is None else build_runtime_graph(report_generator)
    return graph.invoke(
        {
            "file_bytes": file_bytes,
            "audit_id": str(audit_id),
        }
    )


def chunk(text: str, size: int = 1900) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree


@tree.command(name="audit", description="프로젝트 감사를 실행합니다.")
async def audit(interaction: discord.Interaction, file: discord.Attachment) -> None:
    await interaction.response.defer()

    try:
        result = run_audit_pipeline(await file.read(), interaction.id)
    except json.JSONDecodeError:
        await interaction.followup.send("JSON 파일을 읽을 수 없습니다.")
        return
    except Exception as exc:
        await interaction.followup.send("감사 파이프라인 실행 중 오류가 발생했습니다.")
        print(exc)
        return

    metadata = result["metadata"]
    generate_pdf(result["report"], metadata, result["filename"])
    save_audit(
        metadata["project"],
        metadata["score"],
        result["hash"],
        result["filename"],
    )

    for part in chunk(result["report"]):
        await interaction.followup.send(f"```markdown\n{part}\n```")

    await interaction.followup.send(file=discord.File(result["filename"]))


@tree.command(name="audit_history", description="최근 감사 기록을 조회합니다.")
async def history(interaction: discord.Interaction, limit: int = 5) -> None:
    conn = sqlite3.connect("audit.db")
    cur = conn.cursor()
    cur.execute(
        """
        SELECT project_name, score, created_at
        FROM audits
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    )
    rows = cur.fetchall()
    conn.close()

    if not rows:
        await interaction.response.send_message("감사 기록이 없습니다.")
        return

    message = "최근 감사 기록\n\n"
    for project_name, score, created_at in rows:
        message += f"{project_name} | {score} | {created_at[:10]}\n"

    await interaction.response.send_message(message)


@bot.event
async def on_ready() -> None:
    await tree.sync()
    print("Audit bot ready")


def main() -> None:
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN is not set.")

    init_db()
    bot.run(DISCORD_TOKEN)


if __name__ == "__main__":
    main()

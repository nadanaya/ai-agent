import os
import json
import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path

import requests

import discord
from discord.ext import commands
from discord import app_commands

from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch


SYSTEM_PROMPT = """
당신은 협업 프로젝트를 감사하는 독립 감독관이다.

목표
- 프로젝트 종료 감사 보고서 작성
- 판단은 데이터 기반
- 감정적 표현 금지

구조
1 프로젝트 개요
2 구성원 분석
3 리스크 분석
4 책임 구간
5 최종 판정

출력은 Markdown
"""


USER_PROMPT_TEMPLATE = """
다음 프로젝트 데이터 기반으로 감사 보고서를 작성하라.

[PROJECT DATA]
{data}
"""


def load_env_from_file():
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        print(f".env 파일을 찾을 수 없습니다: {env_path}")
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key:
            os.environ[key] = value


def get_token_from_env_file() -> str:
    """DISCORD_TOKEN을 .env에서 직접 읽어온다."""
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        raise RuntimeError(f".env 파일을 찾을 수 없습니다: {env_path}")

    token_value = None
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key == "DISCORD_TOKEN":
            token_value = value
            break

    if not token_value:
        raise RuntimeError("`.env` 파일에서 DISCORD_TOKEN 라인을 찾지 못했거나 값이 비어 있습니다.")

    return token_value


load_env_from_file()

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")

def generate_report_with_local_llm(payload: dict) -> str:
    prompt = USER_PROMPT_TEMPLATE.format(
        data=json.dumps(payload, ensure_ascii=False)
    )

    try:
        resp = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json={
                "model": OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
            },
            timeout=600,
        )
        resp.raise_for_status()
        data = resp.json()
        # Ollama chat API response format
        return data.get("message", {}).get("content", "").strip()
    except Exception as e:
        print("Local LLM error:", e)
        raise


# -----------------------------
# DB
# -----------------------------

def init_db():

    conn = sqlite3.connect("audit.db")
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS audits(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_name TEXT,
        grade TEXT,
        score REAL,
        hash TEXT,
        file_path TEXT,
        created_at TEXT
    )
    """)

    conn.commit()
    conn.close()


def save_audit(project, grade, score, hash_val, path):

    conn = sqlite3.connect("audit.db")
    cur = conn.cursor()

    cur.execute("""
    INSERT INTO audits(project_name,grade,score,hash,file_path,created_at)
    VALUES(?,?,?,?,?,?)
    """,(
        project,
        grade,
        score,
        hash_val,
        path,
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()


# -----------------------------
# Archive
# -----------------------------

def archive_path():

    now = datetime.now()

    path = Path("audit_archive") / str(now.year) / f"{now.month:02d}"

    path.mkdir(parents=True, exist_ok=True)

    return path


# -----------------------------
# PDF
# -----------------------------

def generate_pdf(report, metadata, filename):

    styles = getSampleStyleSheet()

    story = []

    story.append(Paragraph("Project Audit Report", styles["Heading1"]))
    story.append(Spacer(1, 20))

    meta_data = [
        ["Project", metadata["project"]],
        ["Grade", metadata["grade"]],
        ["Score", str(metadata["score"])],
        ["Hash", metadata["hash"]],
        ["Generated", datetime.now().strftime("%Y-%m-%d %H:%M")]
    ]

    table = Table(meta_data, colWidths=[2*inch,4*inch])
    story.append(table)
    story.append(Spacer(1,20))

    for line in report.split("\n"):

        line=line.replace("#","").replace("- ","• ")

        story.append(Paragraph(line, styles["Normal"]))

    doc = SimpleDocTemplate(filename,pagesize=letter)

    doc.build(story)


# -----------------------------
# Score calculation
# -----------------------------

def compute_score(payload):

    proj = payload.get("project_info",{})

    total = proj.get("total_tasks",1)

    completed = proj.get("completed_tasks",0)

    late = proj.get("late_tasks",0)

    completion = completed/total*100

    schedule = max(0,100-(late/total*100))

    members = payload.get("members",[])

    avg_contrib = sum(m.get("contribution_score",0) for m in members)/max(len(members),1)

    score = completion*0.4 + schedule*0.3 + avg_contrib*0.3

    grade=("A" if score>=90 else "B" if score>=75 else "C" if score>=60 else "D")

    payload["final_score"]=round(score,1)

    payload["grade"]=grade

    return payload


# -----------------------------
# Discord
# -----------------------------

intents = discord.Intents.default()
intents.message_content = True  # 접두사 명령어/메시지 내용이 필요할 때 사용

bot = commands.Bot(command_prefix="!", intents=intents)

tree = bot.tree


# -----------------------------
# Helper
# -----------------------------

def chunk(text,size=1900):

    return [text[i:i+size] for i in range(0,len(text),size)]


# -----------------------------
# Slash command /audit
# -----------------------------

@tree.command(name="audit",description="프로젝트 감사 실행")
async def audit(interaction: discord.Interaction, file: discord.Attachment):

    await interaction.response.defer()

    try:

        data_bytes = await file.read()

        payload=json.loads(data_bytes)

    except:

        await interaction.followup.send("JSON 파일이 올바르지 않습니다")

        return


    payload=compute_score(payload)


    try:
        report = generate_report_with_local_llm(payload)

    except Exception as e:

        await interaction.followup.send("AI 생성 오류")

        print(e)

        return


    hash_val=hashlib.sha256(report.encode()).hexdigest()


    path=archive_path()

    filename=str(path/f"audit_{interaction.id}.pdf")


    metadata={
        "project":payload["project_info"].get("name","Unknown"),
        "grade":payload["grade"],
        "score":payload["final_score"],
        "hash":hash_val
    }


    generate_pdf(report,metadata,filename)


    save_audit(
        metadata["project"],
        metadata["grade"],
        metadata["score"],
        hash_val,
        filename
    )


    for part in chunk(report):

        await interaction.followup.send(f"```markdown\n{part}\n```")


    await interaction.followup.send(file=discord.File(filename))


# -----------------------------
# History
# -----------------------------

@tree.command(name="audit_history",description="최근 감사 기록")
async def history(interaction: discord.Interaction, limit:int=5):

    conn=sqlite3.connect("audit.db")

    cur=conn.cursor()

    cur.execute("SELECT project_name,grade,score,created_at FROM audits ORDER BY id DESC LIMIT ?",(limit,))

    rows=cur.fetchall()

    conn.close()


    if not rows:

        await interaction.response.send_message("기록 없음")

        return


    msg="최근 감사 기록\n\n"

    for r in rows:

        msg+=f"{r[0]} | {r[1]} | {r[2]} | {r[3][:10]}\n"


    await interaction.response.send_message(msg)


# -----------------------------
# Startup
# -----------------------------

@bot.event
async def on_ready():

    # 전역 슬래시 커맨드 동기화 (모든 서버 공통)
    # 최초 반영까지 수 분 정도 걸릴 수 있습니다.
    await tree.sync()

    print("Audit Bot Ready")


init_db()

try:
    # .env에서 직접 토큰 읽어서 실행
    bot_token = get_token_from_env_file()
    bot.run(bot_token)
except discord.errors.LoginFailure:
    print("디스코드 로그인 실패: DISCORD_TOKEN 값이 잘못되었거나 만료되었습니다. 개발자 포털에서 새 토큰을 발급해 .env에 다시 넣어 주세요.")
    raise
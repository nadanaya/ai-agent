# AI Agent System

Discord/CLI 기반 프로젝트 운영 에이전트입니다. 회의 요약과 Action Item 추출, 일정 마감
알림, Git 커밋·개발자 이벤트 기반 기여도 근거 수집, 팀원 기여도 스코어링, 최종 Markdown
(+선택적 PDF) 종료 리포트 생성까지 하나의 오케스트레이션 흐름으로 묶습니다.

## Highlights

- 회의록에서 요약과 Action Item을 추출하고, 누락 시 대화 로그를 보완 생성
- Git 커밋 로그와 Dev-Event 일정을 근거로 기여도 증거·마감 태스크를 자동 구성
- 마감 임박/초과 태스크에 대한 알림 계획 생성과 발송 상태 추적
- 팀원별 기여도 점수를 산출하고, 값이 없는 항목은 추측 없이 "확인 필요"로 명시
- 프로젝트 종료 시 회의·일정·기여도·리스크를 종합한 한국어 Markdown 리포트 생성, 한글
  폰트가 적용된 PDF로도 내보내기 가능
- Discord 슬래시 커맨드로 각 에이전트를 개별 실행하거나, 오케스트레이션으로 한 번에 실행

## Tech Stack

| Area | Stack |
| --- | --- |
| Language | Python 3.11+ |
| Workflow | LangGraph, LangChain |
| Bot | discord.py |
| Data | PostgreSQL/Supabase |
| LLM | OpenRouter (OpenAI 호환) |
| Report | ReportLab (PDF), Markdown |
| Quality | pytest, ruff |

## Project Structure

```text
ai_agent/
  common/         설정, 예외, 공통 타입/시간 유틸리티
  db/             PostgreSQL/Fake 리포지토리 구현
  llm/            OpenRouter LLM 클라이언트
  meetings/       회의 요약 워크플로우
  schedule/       일정 추적과 알림 발송
  scoring/        기여도 스코어링 정책과 워크플로우
  evidence/       Git 커밋 기반 기여도 근거 추출
  git_commits/    Git 로그 파싱과 근거/마감 태스크 연동
  dev_events/     Dev-Event 일정 수집과 알림 계획 생성
  reporting/      최종 Markdown/PDF 리포트 생성
  orchestration/  여러 에이전트를 목표(goal) 단위로 순차 실행
  discord_bot/    Discord 슬래시 커맨드 진입점
  cli/            로컬 CLI 진입점
sql/              PostgreSQL/Supabase 스키마 (핵심/회의/일정/스코어링/리포팅)
skills/           에이전트 가이드 문서
run.py            로컬 CLI 실행 진입점
bot.py            Discord 봇 실행 진입점
```

## Getting Started

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
```

`.env.template`을 복사해 `.env`를 만들고 OpenRouter/Supabase/Discord 값을 채웁니다.

```bash
python run.py --help
```

Discord 봇 실행:

```bash
python bot.py
```

Run tests:

```bash
pytest
```

## Testing Evidence

36개 테스트가 통과합니다 (`pytest`) — 회의 요약, 일정 알림, Git 커밋 기반 근거 수집,
스코어링, 리포트 생성(한글 PDF 포함), 오케스트레이션 순차 실행까지 각 워크플로우를
FakeRepository/FakeLLM으로 검증합니다.

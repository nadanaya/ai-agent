# Supabase SQL

`/complete_project` 명령이 동작하려면 `public.projects.status` 컬럼이 필요합니다.

기존 프로젝트 테이블이 이미 있으면 아래 파일만 실행하면 됩니다.

`sql/2026-05-26_add_projects_status.sql`

처음부터 스키마를 세팅할 때는 아래 파일을 기준으로 만들면 됩니다.

`sql/2026-05-26_supabase_schema.sql`

Supabase SQL Editor에서 실행 순서:

1. 기존 DB면 `2026-05-26_add_projects_status.sql`
2. 신규 DB면 `2026-05-26_supabase_schema.sql`
3. 테스트용 데이터가 필요하면 `2026-05-26_seed_complete_project_demo.sql`

상태 허용값:

- `active`
- `completed`
- `archived`

테스트 프로젝트 ID:

- `101`

Discord에서 확인:

1. `/complete_project 101`
2. 상태가 `completed`로 바뀌는지 확인
3. 감사 리포트 본문과 PDF가 채널에 올라오는지 확인

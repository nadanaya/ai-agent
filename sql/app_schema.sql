-- =============================================================================
-- ttakjji application schema — tables the Discord bot reads/writes directly.
--
-- Dialect target: PostgreSQL (local dev cluster or Supabase).
-- Mirrors the column sets referenced in
-- ai_agent_system/ai_agent/_services/project_data.py.
-- Safe to re-run (idempotent).
-- =============================================================================

-- ---------------------------------------------------------------------------
-- projects
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS projects (
    project_id   BIGINT       PRIMARY KEY,
    name         TEXT         NOT NULL,
    start_date   DATE,
    end_date     DATE,
    status       TEXT         NOT NULL DEFAULT 'active',
    data         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- project_members
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS project_members (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id        TEXT,
    project_id       BIGINT       NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    display_name     TEXT,
    name             TEXT,
    role             TEXT         DEFAULT 'N/A',
    completion_rate  NUMERIC,
    deadline_score   NUMERIC,
    activity_score   NUMERIC,
    peer_score       NUMERIC,
    contribution_score NUMERIC
);

CREATE INDEX IF NOT EXISTS idx_project_members_project_id
    ON project_members (project_id);

-- ---------------------------------------------------------------------------
-- project_tasks
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS project_tasks (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id              TEXT,
    project_id           BIGINT       NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    member_id            TEXT,
    assignee_member_id   TEXT,
    assignee_name_raw    TEXT,
    title                TEXT,
    status               TEXT,
    schedule_status      TEXT,
    is_late              BOOLEAN      DEFAULT FALSE,
    due_at               TIMESTAMPTZ,
    due_date             DATE,
    completed_at         TIMESTAMPTZ,
    created_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_project_tasks_project_id
    ON project_tasks (project_id);

-- ---------------------------------------------------------------------------
-- risks
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS risks (
    risk_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id   BIGINT       NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    description  TEXT,
    severity     TEXT,
    resolved     BOOLEAN      DEFAULT FALSE,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_risks_project_id
    ON risks (project_id);

-- ---------------------------------------------------------------------------
-- member_scores  (a.k.a. "contributions" in the code — legacy per-member row)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS member_scores (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id       BIGINT       NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    member_id        TEXT         NOT NULL,
    completion_rate  NUMERIC,
    deadline_score   NUMERIC,
    activity_score   NUMERIC,
    peer_score       NUMERIC,
    final_score      NUMERIC,
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, member_id)
);

-- ---------------------------------------------------------------------------
-- notification_plans
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notification_plans (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_task_id    BIGINT       REFERENCES project_tasks (id) ON DELETE CASCADE,
    notification_type  TEXT,
    intensity          TEXT         DEFAULT 'normal',
    planned_at         TIMESTAMPTZ,
    status             TEXT         DEFAULT 'planned',
    metadata           JSONB        NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_notification_plans_task
    ON notification_plans (project_task_id);

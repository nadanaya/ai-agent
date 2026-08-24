CREATE TABLE IF NOT EXISTS projects_kny (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    start_date DATE,
    end_date DATE,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    data JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS project_members_kny (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL,
    external_member_id TEXT,
    display_name TEXT NOT NULL,
    role TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS project_tasks_kny (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL,
    source_meeting_task_id BIGINT,
    assignee_member_id BIGINT REFERENCES project_members_kny(id) ON DELETE SET NULL,
    assignee_name_raw TEXT,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('draft', 'todo', 'in_progress', 'blocked', 'done', 'cancelled')),
    priority INTEGER NOT NULL DEFAULT 2,
    due_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    schedule_status TEXT NOT NULL DEFAULT 'not_submitted'
        CHECK (schedule_status IN ('not_submitted', 'early', 'on_time', 'late', 'overdue', 'blocked', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'project_members_kny_project_id_fkey'
    ) THEN
        ALTER TABLE project_members_kny
            ADD CONSTRAINT project_members_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'project_tasks_kny_project_id_fkey'
    ) THEN
        ALTER TABLE project_tasks_kny
            ADD CONSTRAINT project_tasks_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;
END $$;

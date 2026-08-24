CREATE TABLE IF NOT EXISTS meeting_threads_kny (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL,
    external_thread_id TEXT NOT NULL,
    title TEXT,
    meeting_date DATE,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meeting_messages_kny (
    id BIGSERIAL PRIMARY KEY,
    meeting_thread_id BIGINT NOT NULL REFERENCES meeting_threads_kny(id) ON DELETE CASCADE,
    external_message_id TEXT,
    author_display_name TEXT,
    content_raw TEXT NOT NULL,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meeting_summaries_kny (
    id BIGSERIAL PRIMARY KEY,
    meeting_thread_id BIGINT NOT NULL REFERENCES meeting_threads_kny(id) ON DELETE CASCADE,
    version_no INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft',
    meeting_date DATE NOT NULL,
    core_topic TEXT NOT NULL,
    summary TEXT NOT NULL,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meeting_action_items_kny (
    id BIGSERIAL PRIMARY KEY,
    meeting_summary_id BIGINT NOT NULL REFERENCES meeting_summaries_kny(id) ON DELETE CASCADE,
    project_task_id BIGINT REFERENCES project_tasks_kny(id) ON DELETE SET NULL,
    assignee_name TEXT NOT NULL,
    task_description TEXT NOT NULL,
    deadline_date DATE,
    rationale TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'meeting_threads_kny_project_id_fkey'
    ) THEN
        ALTER TABLE meeting_threads_kny
            ADD CONSTRAINT meeting_threads_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;
END $$;

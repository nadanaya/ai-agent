CREATE TABLE IF NOT EXISTS project_reports_kny (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL,
    scoring_run_id BIGINT REFERENCES scoring_runs_kny(id) ON DELETE SET NULL,
    report_markdown TEXT NOT NULL,
    pdf_path TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'project_reports_kny_project_id_fkey'
    ) THEN
        ALTER TABLE project_reports_kny
            ADD CONSTRAINT project_reports_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS contribution_evidence_kny (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL,
    member_id BIGINT REFERENCES project_members_kny(id) ON DELETE SET NULL,
    source_type TEXT NOT NULL,
    source_ref TEXT,
    summary TEXT NOT NULL,
    confidence NUMERIC(5,4) NOT NULL DEFAULT 1.0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS scoring_runs_kny (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL,
    policy_name TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS member_scores_kny (
    id BIGSERIAL PRIMARY KEY,
    scoring_run_id BIGINT NOT NULL REFERENCES scoring_runs_kny(id) ON DELETE CASCADE,
    project_id TEXT NOT NULL,
    member_id BIGINT NOT NULL REFERENCES project_members_kny(id) ON DELETE CASCADE,
    score NUMERIC(6,2) NOT NULL,
    completed_task_share NUMERIC(6,4) NOT NULL,
    on_time_task_share NUMERIC(6,4) NOT NULL,
    evidence_share NUMERIC(6,4) NOT NULL,
    rationale JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'contribution_evidence_kny_project_id_fkey'
    ) THEN
        ALTER TABLE contribution_evidence_kny
            ADD CONSTRAINT contribution_evidence_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'scoring_runs_kny_project_id_fkey'
    ) THEN
        ALTER TABLE scoring_runs_kny
            ADD CONSTRAINT scoring_runs_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'member_scores_kny_project_id_fkey'
    ) THEN
        ALTER TABLE member_scores_kny
            ADD CONSTRAINT member_scores_kny_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES projects_kny(project_id) ON DELETE CASCADE;
    END IF;
END $$;

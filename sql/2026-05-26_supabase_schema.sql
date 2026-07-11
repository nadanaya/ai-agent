BEGIN;

CREATE TABLE IF NOT EXISTS public.projects (
    project_id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    start_date DATE,
    end_date DATE,
    status TEXT NOT NULL DEFAULT 'active',
    CONSTRAINT projects_status_check
        CHECK (status IN ('active', 'completed', 'archived'))
);

CREATE TABLE IF NOT EXISTS public.members (
    member_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    role TEXT
);

CREATE TABLE IF NOT EXISTS public.tasks (
    task_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    assigned_to BIGINT REFERENCES public.members(member_id) ON DELETE SET NULL,
    status TEXT NOT NULL,
    is_late BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS public.risks (
    risk_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    resolved BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS public.contributions (
    contribution_id BIGSERIAL PRIMARY KEY,
    project_id BIGINT NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    member_id BIGINT NOT NULL REFERENCES public.members(member_id) ON DELETE CASCADE,
    completion_rate NUMERIC(5,2) NOT NULL DEFAULT 0,
    deadline_score NUMERIC(5,2) NOT NULL DEFAULT 0,
    activity_score NUMERIC(5,2) NOT NULL DEFAULT 0,
    peer_score NUMERIC(5,2) NOT NULL DEFAULT 0,
    final_score NUMERIC(5,2) NOT NULL DEFAULT 0,
    UNIQUE (project_id, member_id)
);

CREATE INDEX IF NOT EXISTS idx_projects_status ON public.projects(status);
CREATE INDEX IF NOT EXISTS idx_members_project_id ON public.members(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_project_id ON public.tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned_to ON public.tasks(assigned_to);
CREATE INDEX IF NOT EXISTS idx_risks_project_id ON public.risks(project_id);
CREATE INDEX IF NOT EXISTS idx_contributions_project_id ON public.contributions(project_id);
CREATE INDEX IF NOT EXISTS idx_contributions_member_id ON public.contributions(member_id);

COMMIT;

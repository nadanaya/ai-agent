CREATE TABLE IF NOT EXISTS reschedule_requests_kny (
    id BIGSERIAL PRIMARY KEY,
    project_task_id BIGINT NOT NULL REFERENCES project_tasks_kny(id) ON DELETE CASCADE,
    requester_member_id BIGINT REFERENCES project_members_kny(id) ON DELETE SET NULL,
    approver_member_id BIGINT REFERENCES project_members_kny(id) ON DELETE SET NULL,
    original_due_at TIMESTAMPTZ NOT NULL,
    proposed_due_at TIMESTAMPTZ NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS notification_plans_kny (
    id BIGSERIAL PRIMARY KEY,
    project_task_id BIGINT NOT NULL REFERENCES project_tasks_kny(id) ON DELETE CASCADE,
    notification_type TEXT NOT NULL,
    intensity TEXT NOT NULL,
    planned_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'planned',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

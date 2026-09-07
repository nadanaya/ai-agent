BEGIN;

ALTER TABLE public.projects
ADD COLUMN IF NOT EXISTS status TEXT;

UPDATE public.projects
SET status = COALESCE(status, 'active')
WHERE status IS NULL;

ALTER TABLE public.projects
ALTER COLUMN status SET DEFAULT 'active';

ALTER TABLE public.projects
ALTER COLUMN status SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'projects_status_check'
    ) THEN
        ALTER TABLE public.projects
        ADD CONSTRAINT projects_status_check
        CHECK (status IN ('active', 'completed', 'archived'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_projects_status
ON public.projects(status);

COMMIT;

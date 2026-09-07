BEGIN;

INSERT INTO public.projects (project_id, name, start_date, end_date, status)
VALUES (101, '테스트 프로젝트', CURRENT_DATE - INTERVAL '14 days', CURRENT_DATE, 'active')
ON CONFLICT (project_id) DO UPDATE
SET
    name = EXCLUDED.name,
    start_date = EXCLUDED.start_date,
    end_date = EXCLUDED.end_date,
    status = EXCLUDED.status;

INSERT INTO public.members (member_id, project_id, name, role)
VALUES
    (1001, 101, 'Kim', 'PM'),
    (1002, 101, 'Lee', 'Developer')
ON CONFLICT (member_id) DO UPDATE
SET
    project_id = EXCLUDED.project_id,
    name = EXCLUDED.name,
    role = EXCLUDED.role;

INSERT INTO public.tasks (task_id, project_id, status, is_late)
VALUES
    (2001, 101, 'completed', FALSE),
    (2002, 101, 'completed', FALSE),
    (2003, 101, 'completed', FALSE),
    (2004, 101, 'completed', TRUE),
    (2005, 101, 'in_progress', FALSE)
ON CONFLICT (task_id) DO UPDATE
SET
    project_id = EXCLUDED.project_id,
    status = EXCLUDED.status,
    is_late = EXCLUDED.is_late;

INSERT INTO public.risks (risk_id, project_id, description, resolved)
VALUES
    (3001, 101, '일정 지연 이슈가 한 차례 발생했습니다.', TRUE),
    (3002, 101, '최종 QA 리소스가 부족했습니다.', FALSE)
ON CONFLICT (risk_id) DO UPDATE
SET
    project_id = EXCLUDED.project_id,
    description = EXCLUDED.description,
    resolved = EXCLUDED.resolved;

INSERT INTO public.contributions (
    contribution_id,
    project_id,
    member_id,
    completion_rate,
    deadline_score,
    activity_score,
    peer_score,
    final_score
)
VALUES
    (4001, 101, 1001, 92, 88, 90, 94, 90.6),
    (4002, 101, 1002, 81, 79, 84, 80, 80.9)
ON CONFLICT (contribution_id) DO UPDATE
SET
    project_id = EXCLUDED.project_id,
    member_id = EXCLUDED.member_id,
    completion_rate = EXCLUDED.completion_rate,
    deadline_score = EXCLUDED.deadline_score,
    activity_score = EXCLUDED.activity_score,
    peer_score = EXCLUDED.peer_score,
    final_score = EXCLUDED.final_score;

COMMIT;

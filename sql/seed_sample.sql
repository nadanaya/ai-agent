-- =============================================================================
-- Sample data for local development — project 101 "따끔 MVP".
-- Re-runnable: clears project 101 rows first, then re-inserts.
-- =============================================================================

BEGIN;

DELETE FROM notification_plans
    WHERE project_task_id IN (SELECT id FROM project_tasks WHERE project_id = 101);
DELETE FROM member_scores   WHERE project_id = 101;
DELETE FROM risks           WHERE project_id = 101;
DELETE FROM project_tasks   WHERE project_id = 101;
DELETE FROM project_members WHERE project_id = 101;
DELETE FROM projects        WHERE project_id = 101;

INSERT INTO projects (project_id, name, start_date, end_date, status, data)
VALUES (101, '따끔 MVP', DATE '2026-07-01', DATE '2026-09-30', 'active', '{}'::jsonb);

INSERT INTO project_members (member_id, project_id, display_name, name, role,
                             completion_rate, deadline_score, activity_score, peer_score, contribution_score)
VALUES
    ('m1', 101, '김서연', '김서연', 'PM',        0.92, 0.88, 0.90, 0.85, 0.89),
    ('m2', 101, '이준호', '이준호', 'Backend',   0.80, 0.70, 0.82, 0.78, 0.77),
    ('m3', 101, '박민지', '박민지', 'Frontend',  0.65, 0.55, 0.70, 0.72, 0.63),
    ('m4', 101, '최도윤', '최도윤', 'Data',      0.75, 0.80, 0.68, 0.74, 0.74);

INSERT INTO member_scores (project_id, member_id, completion_rate, deadline_score, activity_score, peer_score, final_score)
VALUES
    (101, 'm1', 92, 88, 90, 85, 89),
    (101, 'm2', 80, 70, 82, 78, 77),
    (101, 'm3', 65, 55, 70, 72, 63),
    (101, 'm4', 75, 80, 68, 74, 74);

INSERT INTO project_tasks (task_id, project_id, member_id, assignee_member_id, assignee_name_raw,
                           title, status, schedule_status, is_late, due_at, due_date, completed_at)
VALUES
    ('t1', 101, 'm1', 'm1', '김서연', '요구사항 정의서 작성',   'completed',   'on_time', FALSE, TIMESTAMPTZ '2026-07-10 18:00+09', DATE '2026-07-10', TIMESTAMPTZ '2026-07-09 15:00+09'),
    ('t2', 101, 'm2', 'm2', '이준호', 'API 스키마 설계',        'completed',   'late',    TRUE,  TIMESTAMPTZ '2026-07-20 18:00+09', DATE '2026-07-20', TIMESTAMPTZ '2026-07-23 11:00+09'),
    ('t3', 101, 'm2', 'm2', '이준호', '인증 모듈 구현',         'in_progress', 'on_time', FALSE, TIMESTAMPTZ '2026-09-15 18:00+09', DATE '2026-09-15', NULL),
    ('t4', 101, 'm3', 'm3', '박민지', '대시보드 UI',            'in_progress', 'overdue', TRUE,  TIMESTAMPTZ '2026-09-05 18:00+09', DATE '2026-09-05', NULL),
    ('t5', 101, 'm4', 'm4', '최도윤', '점수 산정 파이프라인',   'not_started', 'on_time', FALSE, TIMESTAMPTZ '2026-09-25 18:00+09', DATE '2026-09-25', NULL),
    ('t6', 101, 'm1', 'm1', '김서연', '베타 릴리스 노트',       'not_started', 'on_time', FALSE, TIMESTAMPTZ '2026-09-28 18:00+09', DATE '2026-09-28', NULL);

INSERT INTO risks (project_id, description, severity, resolved)
VALUES
    (101, '인증 모듈 일정 지연으로 통합 테스트 착수가 늦어질 수 있음', 'high',   FALSE),
    (101, '프론트엔드 담당자 리소스 부족',                            'medium', FALSE),
    (101, '외부 API rate limit 정책 변경 가능성',                     'low',    TRUE);

INSERT INTO notification_plans (project_task_id, notification_type, intensity, planned_at, status, metadata)
SELECT id, 'deadline_reminder', 'normal', due_at - INTERVAL '2 days', 'planned',
       jsonb_build_object('task_title', title)
FROM project_tasks
WHERE project_id = 101 AND completed_at IS NULL;

INSERT INTO notification_plans (project_task_id, notification_type, intensity, planned_at, status, metadata)
SELECT id, 'overdue_alert', 'strong', NOW(), 'planned',
       jsonb_build_object('task_title', title)
FROM project_tasks
WHERE project_id = 101 AND is_late AND completed_at IS NULL;

COMMIT;

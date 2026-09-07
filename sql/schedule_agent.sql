-- =============================================================================
-- ScheduleAgent DDL — ttakjji project
-- Owner:        ScheduleAgent
-- Purpose:      Tables for deadline tracking, reschedule requests, and
--               notification audit log.
-- Last updated: 2026-05-01
-- =============================================================================

-- Required for gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------------------------------------------------------------------------
-- Enum types (idempotent — safe to re-run)
-- ---------------------------------------------------------------------------

DO $$ BEGIN
    CREATE TYPE action_status AS ENUM (
        'not_submitted',
        'early',
        'on_time',
        'late',
        'overdue'
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE reschedule_status AS ENUM (
        'pending',
        'approved',
        'rejected'
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
    CREATE TYPE notification_intensity AS ENUM (
        'soft',
        'normal',
        'strong'
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ---------------------------------------------------------------------------
-- Shared trigger function: auto-set updated_at on every UPDATE
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------------
-- Table: action_items
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS action_items (
    id              UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    title           VARCHAR(255)    NOT NULL,
    description     TEXT,
    assignee_id     VARCHAR(64)     NOT NULL,
    team_id         VARCHAR(64)     NOT NULL,
    priority        INTEGER         NOT NULL DEFAULT 2
                                    CHECK (priority BETWEEN 1 AND 3),
    deadline        TIMESTAMPTZ     NOT NULL,
    status          action_status   NOT NULL DEFAULT 'not_submitted',
    notification_intensity
                    notification_intensity
                                    NOT NULL DEFAULT 'normal',
    submitted_at    TIMESTAMPTZ,
    source_meeting_id VARCHAR(64),
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_action_items_assignee_id
    ON action_items (assignee_id);
CREATE INDEX IF NOT EXISTS idx_action_items_deadline
    ON action_items (deadline);
CREATE INDEX IF NOT EXISTS idx_action_items_team_deadline
    ON action_items (team_id, deadline);

DROP TRIGGER IF EXISTS trg_action_items_updated_at ON action_items;
CREATE TRIGGER trg_action_items_updated_at
    BEFORE UPDATE ON action_items
    FOR EACH ROW
    EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------------------
-- Table: reschedule_requests
-- Domain-agnostic: no Discord-specific columns.
-- Discord metadata (message_id, channel_id, interaction_token) will live
-- in a separate adapter table added in Week 4.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS reschedule_requests (
    id                  UUID                PRIMARY KEY DEFAULT gen_random_uuid(),
    action_item_id      UUID                NOT NULL
                                            REFERENCES action_items (id)
                                            ON DELETE CASCADE,
    requester_id        VARCHAR(64)         NOT NULL,
    approver_id         VARCHAR(64)         NOT NULL,
    original_deadline   TIMESTAMPTZ         NOT NULL,
    proposed_deadline   TIMESTAMPTZ         NOT NULL,
    reason              TEXT                NOT NULL,
    status              reschedule_status   NOT NULL DEFAULT 'pending',
    decided_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ         NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ         NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reschedule_requests_action_item_id
    ON reschedule_requests (action_item_id);
CREATE INDEX IF NOT EXISTS idx_reschedule_requests_status
    ON reschedule_requests (status);

DROP TRIGGER IF EXISTS trg_reschedule_requests_updated_at ON reschedule_requests;
CREATE TRIGGER trg_reschedule_requests_updated_at
    BEFORE UPDATE ON reschedule_requests
    FOR EACH ROW
    EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------------------
-- Table: notification_log
-- Append-only audit trail for sent notifications. Prevents duplicate sends.
-- No updated_at column or trigger — rows are never modified after insert.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS notification_log (
    id                  UUID                    PRIMARY KEY DEFAULT gen_random_uuid(),
    action_item_id      UUID                    NOT NULL
                                                REFERENCES action_items (id)
                                                ON DELETE CASCADE,
    notification_type   VARCHAR(16)             NOT NULL,
    intensity           notification_intensity  NOT NULL,
    sent_at             TIMESTAMPTZ             NOT NULL DEFAULT NOW(),
    channel             VARCHAR(16)             NOT NULL,

    CONSTRAINT uq_notification_per_item
        UNIQUE (action_item_id, notification_type)
);

-- UNIQUE constraint above doubles as index for action_item_id lookups
CREATE INDEX IF NOT EXISTS idx_notification_log_sent_at
    ON notification_log (sent_at);

-- Ttakjji scoring MVP v0 minimal schema.
--
-- Dialect target: PostgreSQL.
-- JSON values are stored as JSONB for validation, indexing, and Supabase
-- compatibility.
--
-- Table count: 6

CREATE TABLE IF NOT EXISTS source_events (
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    occurred_at TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL,
    source_uri TEXT,
    source_hash TEXT NOT NULL,
    content_hash TEXT,
    hmac_key_id TEXT,
    consent_ref_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    extractor_version TEXT,
    redaction_status TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    redacted_payload_json JSONB,
    unassigned_evidence_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    PRIMARY KEY (id),
    UNIQUE (project_id, id),
    CHECK (redaction_status IN ('none', 'redacted', 'stored_with_consent'))
);

CREATE TABLE IF NOT EXISTS statuses (
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    summary TEXT NOT NULL,
    state_hash TEXT NOT NULL,
    observed_at TIMESTAMPTZ,
    confidence DOUBLE PRECISION NOT NULL,
    evidence_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    metrics_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (id),
    UNIQUE (project_id, id),
    UNIQUE (project_id, subject_id, kind, state_hash),
    CHECK (confidence >= 0.0 AND confidence <= 1.0)
);

CREATE TABLE IF NOT EXISTS agents (
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    display_name TEXT NOT NULL,
    stable_ref_hash TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (id),
    UNIQUE (project_id, id),
    UNIQUE (project_id, stable_ref_hash),
    CHECK (kind IN ('person', 'team', 'bot', 'ai_agent', 'unknown'))
);

CREATE TABLE IF NOT EXISTS contributions (
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    source_event_id TEXT NOT NULL,
    extraction_result_id TEXT,
    extraction_kind TEXT NOT NULL,
    input_status_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    to_status_id TEXT NOT NULL,
    parent_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    contribution_group_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    activity_type TEXT NOT NULL,
    summary TEXT NOT NULL,
    agent_refs_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    evidence_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    influence_claims_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence DOUBLE PRECISION NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (id),
    UNIQUE (project_id, id),
    UNIQUE (project_id, source_event_id, concept_id, to_status_id),
    FOREIGN KEY (project_id, source_event_id)
        REFERENCES source_events (project_id, id),
    FOREIGN KEY (project_id, to_status_id)
        REFERENCES statuses (project_id, id),
    CHECK (confidence >= 0.0 AND confidence <= 1.0),
    CHECK (ended_at IS NULL OR started_at IS NULL OR ended_at >= started_at),
    CHECK (extraction_kind IN ('observed', 'synthetic', 'manual'))
);

CREATE TABLE IF NOT EXISTS score_edges (
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    src_kind TEXT NOT NULL,
    src_ref_id TEXT NOT NULL,
    dst_kind TEXT NOT NULL,
    dst_ref_id TEXT NOT NULL,
    relation_kind TEXT NOT NULL,
    influence_factor DOUBLE PRECISION,
    influence_basis TEXT NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    scoring BOOLEAN NOT NULL DEFAULT false,
    score_group TEXT,
    concept_id TEXT,
    evidence_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (id),
    UNIQUE (project_id, id),
    CHECK (src_kind IN ('Activity', 'Entity', 'Agent')),
    CHECK (dst_kind IN ('Activity', 'Entity', 'Agent')),
    CHECK (src_kind <> dst_kind OR src_ref_id <> dst_ref_id),
    CHECK (relation_kind IN ('generation', 'usage', 'association', 'attribution', 'derivation', 'communication', 'delegation')),
    CHECK (
        (relation_kind = 'generation' AND src_kind = 'Activity' AND dst_kind = 'Entity')
        OR (relation_kind = 'usage' AND src_kind = 'Entity' AND dst_kind = 'Activity')
        OR (relation_kind = 'association' AND src_kind = 'Agent' AND dst_kind = 'Activity')
        OR (relation_kind = 'attribution' AND src_kind = 'Agent' AND dst_kind = 'Entity')
        OR (relation_kind = 'derivation' AND src_kind = 'Entity' AND dst_kind = 'Entity')
        OR (relation_kind = 'communication' AND src_kind = 'Activity' AND dst_kind = 'Activity')
        OR (relation_kind = 'delegation' AND src_kind = 'Agent' AND dst_kind = 'Agent')
    ),
    CHECK (influence_factor IS NULL OR influence_factor >= 0.0),
    CHECK (confidence >= 0.0 AND confidence <= 1.0),
    CHECK (NOT scoring OR concept_id IS NOT NULL),
    CHECK (
        NOT scoring
        OR influence_basis NOT IN ('explicit_user_claim', 'self_claim', 'disabled_role_prior', 'disabled_model_estimate')
    )
);

CREATE TABLE IF NOT EXISTS scoring_runs (
    id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    graph_hash TEXT NOT NULL,
    graph_rows_manifest_hash TEXT NOT NULL,
    row_manifest_json JSONB NOT NULL,
    canonicalization_version TEXT NOT NULL,
    source_table_set_json JSONB NOT NULL,
    algorithm_version TEXT NOT NULL,
    algorithm_hash TEXT NOT NULL,
    normalization_strategy TEXT NOT NULL,
    scoring_policy_id TEXT NOT NULL,
    scoring_policy_version TEXT NOT NULL,
    scoring_policy_hash TEXT NOT NULL,
    scoring_policy_json JSONB NOT NULL,
    schema_version TEXT NOT NULL,
    migration_set_hash TEXT NOT NULL,
    backend TEXT NOT NULL,
    catalog_name TEXT NOT NULL,
    schema_name TEXT NOT NULL,
    final_values_json JSONB NOT NULL,
    final_value_rationale_json JSONB NOT NULL,
    agent_scores_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    contribution_scores_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    propagation_steps_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    use_limitation TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (id),
    UNIQUE (project_id, id),
    CHECK (normalization_strategy = 'target_wide_incoming_edges'),
    CHECK (use_limitation = 'decision_support_only'),
    CHECK (status IN ('running', 'completed', 'failed')),
    CHECK (
        (status = 'running' AND completed_at IS NULL)
        OR (status IN ('completed', 'failed') AND completed_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_source_events_project
    ON source_events (project_id);

CREATE INDEX IF NOT EXISTS idx_statuses_subject
    ON statuses (project_id, subject_id, kind);

CREATE INDEX IF NOT EXISTS idx_contributions_source
    ON contributions (project_id, source_event_id);

CREATE INDEX IF NOT EXISTS idx_contributions_to_status
    ON contributions (project_id, to_status_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_score_edges_identity_with_concept
    ON score_edges (
        project_id,
        src_kind,
        src_ref_id,
        dst_kind,
        dst_ref_id,
        relation_kind,
        concept_id
    )
    WHERE concept_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_score_edges_identity_without_concept
    ON score_edges (
        project_id,
        src_kind,
        src_ref_id,
        dst_kind,
        dst_ref_id,
        relation_kind
    )
    WHERE concept_id IS NULL;

CREATE INDEX IF NOT EXISTS idx_score_edges_dst_scoring
    ON score_edges (project_id, dst_kind, dst_ref_id, scoring);

CREATE INDEX IF NOT EXISTS idx_score_edges_src_scoring
    ON score_edges (project_id, src_kind, src_ref_id, scoring);

CREATE INDEX IF NOT EXISTS idx_score_edges_concept
    ON score_edges (project_id, dst_kind, dst_ref_id, concept_id, scoring);

CREATE INDEX IF NOT EXISTS idx_scoring_runs_project
    ON scoring_runs (project_id, started_at);

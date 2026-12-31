"""Idempotent PostgreSQL DDL schema for AgentGate Studio."""

from __future__ import annotations

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ag_users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    phone TEXT,
    auth_provider TEXT NOT NULL DEFAULT 'password',
    role TEXT NOT NULL DEFAULT 'owner',
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES ag_users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    member_ids TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_workspace_members (
    workspace_id TEXT NOT NULL REFERENCES ag_workspaces(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'editor',
    invited_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE IF NOT EXISTS ag_environments (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES ag_workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    variables TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_collections (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES ag_workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    requests TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_agents (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_workflows (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_run_history (
    run_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    summary TEXT NOT NULL,
    report TEXT NOT NULL,
    generated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_custom_scenarios (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_studio_models (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_datasets (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    version INTEGER NOT NULL DEFAULT 1,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_audit_logs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'global',
    actor_id TEXT NOT NULL,
    role TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    request_id TEXT NOT NULL DEFAULT '',
    metadata TEXT NOT NULL DEFAULT '{}',
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_subscriptions (
    workspace_id TEXT PRIMARY KEY,
    plan TEXT NOT NULL DEFAULT 'free',
    status TEXT NOT NULL DEFAULT 'active',
    stripe_customer_id TEXT,
    stripe_subscription_id TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ag_usage_events (
    workspace_id TEXT NOT NULL,
    period TEXT NOT NULL,
    runs_used INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, period)
);
"""

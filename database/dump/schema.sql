-- DriveLegal chatbot — Postgres schema (chats + accounts). The app also creates these automatically on first start
-- (CREATE TABLE IF NOT EXISTS), so loading this file is optional; it is here for DBAs and for review.
-- The audited law graph is NOT in Postgres: it is the read-only SQLite file database/law_graph/drivelegal.db.
CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,
    email       TEXT UNIQUE NOT NULL,
    name        TEXT,
    picture     TEXT,
    google_sub  TEXT UNIQUE,
    device_id   TEXT UNIQUE,
    created_at  BIGINT,
    updated_at  BIGINT
);
CREATE TABLE IF NOT EXISTS sessions (
    id            TEXT PRIMARY KEY,
    title         TEXT,
    mode          TEXT,
    created_at    BIGINT,
    updated_at    BIGINT,
    summary_json  TEXT,
    user_id       TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id            BIGSERIAL PRIMARY KEY,
    session_id    TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role          TEXT NOT NULL,
    content       TEXT,
    payload_json  TEXT,
    created_at    BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

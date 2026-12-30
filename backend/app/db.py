import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from .config import data_dir

SCHEMA_VERSION = 9
SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS folders_by_project ON folders(project_id);
-- Which files the search index holds, and the state they were in when read.
CREATE TABLE IF NOT EXISTS indexed_files (
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    size INTEGER NOT NULL,
    modified_ns INTEGER NOT NULL,
    note TEXT,
    PRIMARY KEY (folder_id, path)
);
-- Proposals of the File Manager Agent. Applied ones are the undo log, so they refer to
-- the folder by its address: withdrawing and allowing it again must not lose them.
CREATE TABLE IF NOT EXISTS tidy_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    root TEXT NOT NULL,
    base TEXT NOT NULL,
    applied_at TEXT
);
CREATE TABLE IF NOT EXISTS tidy_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL REFERENCES tidy_plans(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    category TEXT NOT NULL,
    topic TEXT NOT NULL,
    relevance TEXT NOT NULL,
    reason TEXT NOT NULL,
    size INTEGER NOT NULL,
    modified_ns INTEGER NOT NULL,
    target TEXT,
    state TEXT NOT NULL DEFAULT 'proposed',
    made_folders TEXT NOT NULL DEFAULT '[]',
    error TEXT
);
CREATE INDEX IF NOT EXISTS tidy_items_by_plan ON tidy_items(plan_id);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    statements TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_messages_by_project ON chat_messages(project_id);
-- Separate from the message, so a citation can follow a file that the app moves.
-- folder_id is no foreign key: an old answer stays readable after access is withdrawn.
CREATE TABLE IF NOT EXISTS chat_sources (
    message_id INTEGER NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    folder_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    place TEXT NOT NULL,
    PRIMARY KEY (message_id, number)
);
-- slot is 'current', or 'imported' while a template read from a document awaits approval.
CREATE TABLE IF NOT EXISTS templates (
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    slot TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (project_id, slot)
);
-- The last check of a draft against the template, and the state the draft was in.
CREATE TABLE IF NOT EXISTS structure_checks (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    size INTEGER NOT NULL,
    modified_ns INTEGER NOT NULL,
    result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_settings (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    data TEXT NOT NULL
);
-- The last search or reference check.
CREATE TABLE IF NOT EXISTS research_runs (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    data TEXT NOT NULL
);
-- Papers from the internet. state is 'found' until the user approves or rejects them.
-- accepted lists the objections the user saw and approved anyway.
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    position INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'found',
    accepted TEXT NOT NULL DEFAULT '[]',
    data TEXT NOT NULL,
    UNIQUE (project_id, key)
);
-- What is needed to cite a document, and whether drafts may use it. data holds the details.
CREATE TABLE IF NOT EXISTS document_details (
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    size INTEGER NOT NULL,
    modified_ns INTEGER NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (folder_id, path)
);
-- One draft per chapter.
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    chapter TEXT NOT NULL,
    data TEXT NOT NULL,
    UNIQUE (project_id, chapter)
);
-- A passage of a document (folder_id and path) or an approved paper (paper is sources.key).
-- data keeps the passage and the citation details, so a draft stays readable later.
CREATE TABLE IF NOT EXISTS draft_sources (
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    folder_id INTEGER,
    path TEXT,
    paper TEXT,
    data TEXT NOT NULL,
    PRIMARY KEY (draft_id, number)
);
-- What the agents did, for the Agent Office. steps is a JSON list.
CREATE TABLE IF NOT EXISTS agent_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    state TEXT NOT NULL,
    note TEXT NOT NULL,
    tab TEXT,
    started REAL NOT NULL,
    seconds REAL NOT NULL,
    steps TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS agent_tasks_by_project ON agent_tasks(project_id);
-- Keys for online services. secret is encrypted by Windows, see vault.py.
CREATE TABLE IF NOT EXISTS api_keys (
    service TEXT PRIMARY KEY,
    secret BLOB NOT NULL,
    ending TEXT NOT NULL
);
-- Only projects listed here may send text to a cloud model.
CREATE TABLE IF NOT EXISTS cloud_projects (
    project_id INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    service TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cloud_usage (
    day TEXT NOT NULL,
    service TEXT NOT NULL,
    model TEXT NOT NULL,
    requests INTEGER NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    cost REAL,
    PRIMARY KEY (day, service, model)
);
"""


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database; commit on success, roll back on error."""
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / "loxic.db")
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        if db.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
            db.executescript(SCHEMA)
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        with db:
            yield db
    finally:
        db.close()

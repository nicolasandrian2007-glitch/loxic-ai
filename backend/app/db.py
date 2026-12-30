import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from .config import data_dir

SCHEMA_VERSION = 3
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

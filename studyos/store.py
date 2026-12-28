"""SQLite persistence. This module is independent of the desktop UI."""
from __future__ import annotations

import csv
import os
import shutil
import sqlite3
from . import schema, writing
import tempfile
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

STATUS = ("Not started", "In progress", "Submitted", "Completed")
PRIORITY = ("Low", "Normal", "High", "Urgent")
KINDS = ("Assignment", "Reading", "Quiz", "Exam", "Discussion", "Project", "Other")
SOURCE_TYPES = ("Webpage", "Book", "Journal article", "Other")
COLORS = ("Teal", "Blue", "Purple", "Orange", "Rose", "Green")
SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL DEFAULT '', name TEXT NOT NULL,
    instructor TEXT NOT NULL DEFAULT '', term TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT 'Teal', detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    title TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'Assignment', due_date TEXT,
    status TEXT NOT NULL DEFAULT 'Not started', priority TEXT NOT NULL DEFAULT 'Normal',
    detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    assignment_id INTEGER REFERENCES assignments(id) ON DELETE SET NULL,
    title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    assignment_id INTEGER REFERENCES assignments(id) ON DELETE SET NULL,
    title TEXT NOT NULL, source_type TEXT NOT NULL DEFAULT 'Webpage',
    author TEXT NOT NULL DEFAULT '', year TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '', journal TEXT NOT NULL DEFAULT '',
    volume_issue TEXT NOT NULL DEFAULT '', pages TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '', doi TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    assignment_id INTEGER REFERENCES assignments(id) ON DELETE SET NULL,
    title TEXT NOT NULL, outline TEXT NOT NULL DEFAULT '', draft TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY, assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    name TEXT NOT NULL, content BLOB NOT NULL, size INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS flashcards (id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL, front TEXT NOT NULL, back TEXT NOT NULL, due TEXT NOT NULL, interval INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS study_sessions (id INTEGER PRIMARY KEY, course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL, day TEXT NOT NULL, seconds INTEGER NOT NULL CHECK(seconds>0));
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_assignments_due ON assignments(due_date);
CREATE INDEX IF NOT EXISTS idx_assignments_course ON assignments(course_id);
CREATE INDEX IF NOT EXISTS idx_notes_course ON notes(course_id);
CREATE INDEX IF NOT EXISTS idx_sources_assignment ON sources(assignment_id);
CREATE INDEX IF NOT EXISTS idx_papers_assignment ON papers(assignment_id);
CREATE INDEX IF NOT EXISTS idx_attachments_assignment ON attachments(assignment_id);
"""
FIELDS = {
    "courses": {"code", "name", "instructor", "term", "color", "detail","email","phone","hours","office","term_id"},
    "assignments": {"course_id", "title", "kind", "due_date", "status", "priority", "detail","rubric"},
    "notes": {"course_id", "assignment_id", "title", "body", "tags", "updated_at","module_id"},
    "sources": {"course_id", "assignment_id", "title", "source_type", "author", "year", "publisher",
                "journal", "volume_issue", "pages", "url", "doi", "tags", "notes", "updated_at"},
    "papers": {"course_id", "assignment_id", "title", "outline", "draft", "updated_at", *writing.COLUMNS},
}
TABLES = set(FIELDS) | {"attachments", "settings"}


def now():
    return datetime.now().isoformat(timespec="seconds")


def apa_reference(source: dict) -> str:
    """Basic reference builder; user supplies APA-formatted author names and checks formatting."""
    s = {k: str(v or "").strip() for k, v in source.items()}
    author = s.get("author", "")
    year = s.get("year", "") or "n.d."
    title = s.get("title", "").rstrip(".") or "Untitled"
    publisher = s.get("publisher", "")
    doi = s.get("doi", "")
    url = s.get("url", "")
    if doi:
        doi = doi if doi.startswith(("http://", "https://")) else "https://doi.org/" + doi
    link = doi or url
    kind = s.get("source_type", "Webpage")
    lead = f"{author.rstrip('.')}. ({year}). {title}." if author else f"{title}. ({year})."
    if kind == "Journal article":
        journal = s.get("journal", "")
        parts = [p for p in (journal, s.get("volume_issue", ""), s.get("pages", "")) if p]
        if parts:
            lead += " " + ", ".join(parts).rstrip(".") + "."
    elif publisher and publisher.casefold() != author.casefold():
        lead += " " + publisher.rstrip(".") + "."
    if link:
        lead += " " + link
    return lead


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connection(self):
        con = sqlite3.connect(self.path, timeout=8)
        con.row_factory = sqlite3.Row
        schema.configure(con)
        try:
            yield con
            if con.in_transaction and con.execute("PRAGMA user_version").fetchone()[0]==schema.VERSION:
                con.execute("UPDATE attachments SET sha256=study_digest(content) WHERE sha256=''")
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def initialize(self):
        schema.initialize(self, SCHEMA)

    def _table(self, table):
        if table not in FIELDS:
            raise ValueError("Unknown table")
        return table

    def _validate(self, table, values):
        self._table(table)
        data = dict(values)
        if set(data) - FIELDS[table]:
            raise ValueError("Unknown fields")
        required = "name" if table == "courses" else "title"
        if required in data and (not str(data[required] or "").strip()):
            raise ValueError("A title or name is required.")
        if required in data:
            data[required] = str(data[required]).strip()
        if table == "assignments":
            if data.get("due_date"):
                data["due_date"] = date.fromisoformat(str(data["due_date"])).isoformat()
            for key, choices in (("status", STATUS), ("priority", PRIORITY), ("kind", KINDS)):
                if key in data and data[key] not in choices:
                    raise ValueError(f"Invalid {key}.")
        if "updated_at" in FIELDS[table]:
            data["updated_at"] = now()
        return data

    def create(self, table, values):
        data = self._validate(table, values)
        keys = list(data)
        if ("name" if table == "courses" else "title") not in data:
            raise ValueError("A name or title is required.")
        with self.connection() as con:
            if table=="papers":
                return writing.save(con,data,label="Created")["id"]
            cur = con.execute(f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})", list(data.values()))
            return cur.lastrowid

    def update(self, table, record_id, values):
        data = self._validate(table, values)
        if not data:
            return
        with self.connection() as con:
            if table=="papers":
                writing.save(con,data,record_id)
                return
            if table=="notes" and "course_id" in data:
                con.execute("""UPDATE notes SET module_id=NULL WHERE id=? AND module_id IS NOT NULL
                          AND course_id IS NOT ?""",(record_id,data["course_id"]))
            cur = con.execute(f"UPDATE {table} SET {','.join(k+'=?' for k in data)} WHERE id=?", [*data.values(), record_id])
            if cur.rowcount != 1:
                raise ValueError("Record no longer exists.")

    def delete(self, table, record_id):
        self._table(table)
        with self.connection() as con:
            con.execute(f"DELETE FROM {table} WHERE id=?", (record_id,))

    def get(self, table, record_id):
        self._table(table)
        with self.connection() as con:
            row = con.execute(f"SELECT * FROM {table} WHERE id=?", (record_id,)).fetchone()
            return dict(row) if row else None

    def list(self, table, course_id=None, assignment_id=None, search=""):
        self._table(table)
        conditions, params = [], []
        if table == "courses":
            sql = "SELECT t.* FROM courses t"
            search_cols = ["name", "code", "instructor", "term", "detail"]
            order = "t.name COLLATE NOCASE, t.id"
        else:
            sql = f"SELECT t.*,c.name AS course_name,c.code AS course_code FROM {table} t LEFT JOIN courses c ON c.id=t.course_id"
            if table in ("sources", "notes", "papers"):
                sql = sql.replace("c.code AS course_code", "c.code AS course_code,a.title AS assignment_title")
                sql += " LEFT JOIN assignments a ON a.id=t.assignment_id"
            if course_id is not None:
                conditions.append("t.course_id=?")
                params.append(course_id)
            if assignment_id is not None and table in ("sources", "notes", "papers"):
                conditions.append("t.assignment_id=?")
                params.append(assignment_id)
            search_cols = {
                "assignments": ["title", "detail", "kind", "status", "priority"],
                "notes": ["title", "body", "tags"],
                "sources": ["title", "author", "tags", "notes", "publisher", "journal", "url", "doi"],
                "papers": ["title", "outline", "draft"],
            }[table]
            order = ("CASE WHEN t.status IN ('Completed','Submitted') THEN 1 ELSE 0 END, "
                     "CASE WHEN t.due_date IS NULL OR t.due_date='' THEN 1 ELSE 0 END,t.due_date,t.id"
                     if table == "assignments" else "t.updated_at DESC,t.id DESC")
        if search.strip():
            conditions.append("(" + " OR ".join("LOWER(COALESCE(t."+c+",'')) LIKE ?" for c in search_cols) + ")")
            params.extend(["%"+search.strip().lower()+"%"] * len(search_cols))
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY " + order
        with self.connection() as con:
            return [dict(row) for row in con.execute(sql, params)]

    def due(self, start=None, end=None, include_done=False):
        result = []
        for row in self.list("assignments"):
            due = row["due_date"]
            if not due or (start and due < start) or (end and due > end):
                continue
            if not include_done and row["status"] in ("Completed", "Submitted"):
                continue
            result.append(row)
        return result

    def attach(self, assignment_id, path):
        path = Path(path)
        if path.stat().st_size > 50 * 1024 * 1024:
            raise ValueError("Attachments are limited to 50 MB each.")
        content = path.read_bytes()
        if len(content) > 50 * 1024 * 1024:
            raise ValueError("Attachments are limited to 50 MB each.")
        with self.connection() as con:
            return con.execute(
                "INSERT INTO attachments(assignment_id,name,content,size) VALUES(?,?,?,?)",
                (assignment_id, path.name, content, len(content))
            ).lastrowid

    def attachments(self, assignment_id):
        with self.connection() as con:
            return [dict(r) for r in con.execute(
                "SELECT id,name,size,created_at FROM attachments WHERE assignment_id=? ORDER BY id DESC", (assignment_id,)
            )]

    def export_attachment(self, attachment_id, path):
        if Path(path).resolve()==self.path.resolve():
            raise ValueError("Choose a different destination.")
        with self.connection() as con:
            data = con.execute("SELECT content FROM attachments WHERE id=?", (attachment_id,)).fetchone()
            if not data:
                raise ValueError("Attachment no longer exists.")
            if not con.execute("SELECT 1 FROM attachments WHERE id=? AND sha256=study_digest(content) AND size=length(content)",(attachment_id,)).fetchone():
                raise ValueError("Attachment failed integrity verification.")
            Path(path).write_bytes(data["content"])

    def delete_attachment(self, attachment_id):
        with self.connection() as con:
            con.execute("DELETE FROM attachments WHERE id=?", (attachment_id,))

    def get_setting(self, key, default=""):
        with self.connection() as con:
            r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return r[0] if r else default

    def set_setting(self, key, value):
        with self.connection() as con:
            con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    def backup(self, path, verify=True):
        dest = Path(path)
        if dest.resolve() == self.path.resolve():
            raise ValueError("Choose a different backup location.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".sqlite3", dir=dest.parent)
        os.close(fd)
        try:
            with self.connection() as source:
                target = sqlite3.connect(tmp)
                try:
                    source.backup(target)
                    if verify and target.execute("PRAGMA user_version").fetchone()[0]==schema.VERSION:
                        schema.configure(target)
                        schema.validate(target,schema.VERSION)
                        schema.verify_files(target)
                        from .exam import verify_history
                        verify_history(target)
                        from .insights import verify_activity
                        verify_activity(target)
                finally:
                    target.close()
            os.replace(tmp, dest)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def restore(self, path):
        path = Path(path)
        if path.resolve() == self.path.resolve():
            raise ValueError("Choose a backup rather than the active database.")
        if not path.is_file():
            raise ValueError("Backup file was not found.")
        fd, tmp = tempfile.mkstemp(suffix=".sqlite3", dir=self.path.parent)
        os.close(fd)
        try:
            shutil.copyfile(path, tmp)
            schema.prepare_restore(tmp, SCHEMA)
            safety = self.path.with_name("pre-restore-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".sqlite3")
            self.backup(safety,verify=False)
            os.replace(tmp, self.path)
            self.__dict__.pop("_file_text",None)
            return safety
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def export_assignments(self, path):
        fields = ["title", "course_name", "course_code", "kind", "due_date", "priority", "status", "detail"]
        def safe_cell(value):
            # Avoid activating spreadsheet formulas in exported free text.
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
                return "'" + value
            return value
        with Path(path).open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for row in self.list("assignments"):
                writer.writerow({field: safe_cell(row.get(field)) for field in fields})

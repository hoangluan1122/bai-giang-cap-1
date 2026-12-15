"""Lưu trữ bản đầu: SQLite + thư mục local (chạy ngay, không cần Supabase).

Điểm nối sản xuất: thay lớp này bằng PostgreSQL/Supabase (bảng theo tài liệu
kiến trúc mục 5) và Storage cho ảnh/PPTX; API và schema giữ nguyên.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[3]  # gốc repo
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("DATABASE_PATH", DATA_DIR / "app.db"))
UPLOAD_DIR = DATA_DIR / "uploads"
EXPORT_DIR = DATA_DIR / "exports"

_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock, connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS lessons (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                grade INTEGER NOT NULL,
                subject TEXT NOT NULL,
                book_series TEXT NOT NULL DEFAULT '',
                duration_min INTEGER NOT NULL DEFAULT 35,
                status TEXT NOT NULL DEFAULT 'created',
                extraction_json TEXT,
                plan_json TEXT,
                theme TEXT NOT NULL DEFAULT 'vuon-xanh',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS lesson_pages (
                id TEXT PRIMARY KEY,
                lesson_id TEXT NOT NULL REFERENCES lessons(id),
                position INTEGER NOT NULL,
                filename TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                content_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ai_jobs (
                id TEXT PRIMARY KEY,
                lesson_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                status TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                created_at TEXT NOT NULL,
                finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS exports (
                id TEXT PRIMARY KEY,
                lesson_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS usage_ledger (
                id TEXT PRIMARY KEY,
                lesson_id TEXT,
                stage TEXT NOT NULL,
                model TEXT NOT NULL,
                input_tokens INTEGER,
                output_tokens INTEGER,
                created_at TEXT NOT NULL,
                calls INTEGER,
                cost_usd REAL
            );
            """
        )
        # nâng cấp CSDL cũ (bản MVP đầu chưa có 2 cột này)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(usage_ledger)")}
        for col, typ in (("calls", "INTEGER"), ("cost_usd", "REAL")):
            if col not in cols:
                conn.execute(f"ALTER TABLE usage_ledger ADD COLUMN {col} {typ}")


def create_lesson(data: dict) -> dict:
    lesson_id = uuid.uuid4().hex[:16]
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO lessons (id,title,grade,subject,book_series,duration_min,status,created_at,updated_at)"
            " VALUES (?,?,?,?,?,?, 'created', ?, ?)",
            (lesson_id, data["title"], data["grade"], data["subject"],
             data.get("book_series", ""), data.get("duration_min", 35), _now(), _now()),
        )
    return get_lesson(lesson_id)


def get_lesson(lesson_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM lessons WHERE id=?", (lesson_id,)).fetchone()
        if row is None:
            return None
        lesson = dict(row)
        pages = conn.execute(
            "SELECT * FROM lesson_pages WHERE lesson_id=? ORDER BY position", (lesson_id,)
        ).fetchall()
    lesson["pages"] = [dict(p) for p in pages]
    lesson["extraction"] = json.loads(lesson.pop("extraction_json")) if lesson.get("extraction_json") else None
    lesson["plan"] = json.loads(lesson.pop("plan_json")) if lesson.get("plan_json") else None
    return lesson


def update_lesson(lesson_id: str, **fields) -> None:
    if not fields:
        return
    fields["updated_at"] = _now()
    cols = ", ".join(f"{k}=?" for k in fields)
    with _lock, connect() as conn:
        conn.execute(f"UPDATE lessons SET {cols} WHERE id=?", (*fields.values(), lesson_id))


def add_page(lesson_id: str, filename: str, stored_name: str, content_type: str,
             size_bytes: int, sha256: str) -> dict:
    page_id = uuid.uuid4().hex[:16]
    with _lock, connect() as conn:
        pos = conn.execute(
            "SELECT COALESCE(MAX(position),0)+1 AS p FROM lesson_pages WHERE lesson_id=?",
            (lesson_id,),
        ).fetchone()["p"]
        conn.execute(
            "INSERT INTO lesson_pages VALUES (?,?,?,?,?,?,?,?,?)",
            (page_id, lesson_id, pos, filename, stored_name, content_type, size_bytes, sha256, _now()),
        )
    return {"id": page_id, "position": pos, "filename": filename,
            "stored_name": stored_name, "size_bytes": size_bytes, "sha256": sha256}


def record_job(lesson_id: str, stage: str, status: str, is_demo: bool,
               error: str | None = None) -> None:
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO ai_jobs VALUES (?,?,?,?,?,?,?,?)",
            (uuid.uuid4().hex[:16], lesson_id, stage, status, int(is_demo), error, _now(), _now()),
        )


def record_usage(lesson_id: str, stage: str, model: str, input_tokens: int | None,
                 output_tokens: int | None, calls: int = 1, cost_usd: float | None = None) -> None:
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO usage_ledger (id, lesson_id, stage, model, input_tokens, output_tokens,"
            " created_at, calls, cost_usd) VALUES (?,?,?,?,?,?,?,?,?)",
            (uuid.uuid4().hex[:16], lesson_id, stage, model, input_tokens, output_tokens, _now(),
             calls, cost_usd),
        )


def record_export(lesson_id: str, filename: str, size_bytes: int) -> None:
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO exports VALUES (?,?,?,?,?)",
            (uuid.uuid4().hex[:16], lesson_id, filename, size_bytes, _now()),
        )

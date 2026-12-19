"""A tiny vector store: SQLite for the data, NumPy for the similarity search.

Good up to a few thousand chunks per course, which covers any semester.
Swap for pgvector or Chroma later if the project grows.
"""
import sqlite3
import time

import numpy as np

from . import config


def _db() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init() -> None:
    with _db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            filename TEXT NOT NULL,
            pages INTEGER NOT NULL,
            embed_model TEXT NOT NULL,
            created REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
            page INTEGER NOT NULL,
            text TEXT NOT NULL,
            vec BLOB NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_chunks_course ON chunks(course_id);
        """)


def add_course(name: str, filename: str, pages: int, chunks: list[dict], vectors: list[list[float]]) -> int:
    with _db() as con:
        cur = con.execute(
            "INSERT INTO courses (name, filename, pages, embed_model, created) VALUES (?,?,?,?,?)",
            (name, filename, pages, config.embed_model(), time.time()),
        )
        cid = cur.lastrowid
        con.executemany(
            "INSERT INTO chunks (course_id, page, text, vec) VALUES (?,?,?,?)",
            [(cid, c["page"], c["text"], np.asarray(v, dtype=np.float32).tobytes())
             for c, v in zip(chunks, vectors)],
        )
        return cid


def list_courses() -> list[dict]:
    with _db() as con:
        rows = con.execute("""
            SELECT c.id, c.name, c.filename, c.pages, c.embed_model, c.created, COUNT(k.id) AS chunks
            FROM courses c LEFT JOIN chunks k ON k.course_id = c.id
            GROUP BY c.id ORDER BY c.created DESC""").fetchall()
        return [dict(r) for r in rows]


def get_course(cid: int) -> dict | None:
    with _db() as con:
        row = con.execute("SELECT * FROM courses WHERE id = ?", (cid,)).fetchone()
        return dict(row) if row else None


def delete_course(cid: int) -> None:
    with _db() as con:
        con.execute("DELETE FROM courses WHERE id = ?", (cid,))


def all_chunks(cid: int) -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT id, page, text FROM chunks WHERE course_id = ? ORDER BY id", (cid,)).fetchall()
        return [dict(r) for r in rows]


def search(cid: int, query_vec: list[float], k: int) -> list[dict]:
    """Return the k chunks whose vectors point the most in the same direction as the question (cosine similarity)."""
    with _db() as con:
        rows = con.execute("SELECT page, text, vec FROM chunks WHERE course_id = ?", (cid,)).fetchall()
    if not rows:
        return []
    mat = np.vstack([np.frombuffer(r["vec"], dtype=np.float32) for r in rows])
    q = np.asarray(query_vec, dtype=np.float32)
    if mat.shape[1] != q.shape[0]:
        raise ValueError("embedding size mismatch")
    scores = (mat @ q) / (np.linalg.norm(mat, axis=1) * np.linalg.norm(q) + 1e-9)
    best = np.argsort(-scores)[:k]
    return [{"page": rows[i]["page"], "text": rows[i]["text"], "score": float(scores[i])} for i in best]

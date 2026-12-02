import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "resibo.db"


@contextmanager
def get_conn():
    # One short-lived connection per call keeps this safe with FastAPI's threads
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS scans (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at   TEXT NOT NULL DEFAULT (datetime('now')),
                filename     TEXT,
                content_type TEXT,
                image        BLOB NOT NULL,
                raw_lines    TEXT NOT NULL,   -- OCR text rows, JSON array
                store        TEXT,
                date         TEXT,
                total        REAL,
                category     TEXT
            );

            CREATE TABLE IF NOT EXISTS scan_items (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_id INTEGER NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
                name    TEXT NOT NULL,
                price   REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_items_scan ON scan_items(scan_id);

            CREATE TABLE IF NOT EXISTS budgets (
                category      TEXT PRIMARY KEY,
                monthly_limit REAL NOT NULL CHECK (monthly_limit >= 0)
            );
            """
        )
        _migrate_db(conn)


def _migrate_db(conn) -> None:
    # Add columns introduced after the initial schema so existing DBs upgrade in place.
    cols = {r[1] for r in conn.execute("PRAGMA table_info(scans)").fetchall()}
    if "category" not in cols:
        conn.execute("ALTER TABLE scans ADD COLUMN category TEXT")


def save_scan(
    filename: str | None,
    content_type: str | None,
    image: bytes,
    lines: list[str],
    result: dict,
) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO scans
               (filename, content_type, image, raw_lines, store, date, total, category)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                filename,
                content_type,
                image,
                json.dumps(lines, ensure_ascii=False),
                result["store"],
                result["date"],
                result["total"],
                result.get("category"),
            ),
        )
        scan_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO scan_items (scan_id, name, price) VALUES (?, ?, ?)",
            [(scan_id, i["name"], i["price"]) for i in result["items"]],
        )
        return scan_id


def delete_scan(scan_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
        return cur.rowcount > 0


def update_scan(scan_id: int, result: dict) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE scans SET store = ?, date = ?, total = ?, category = ? WHERE id = ?",
            (
                result["store"],
                result["date"],
                result["total"],
                result.get("category"),
                scan_id,
            ),
        )
        if cur.rowcount == 0:
            return False

        conn.execute("DELETE FROM scan_items WHERE scan_id = ?", (scan_id,))
        conn.executemany(
            "INSERT INTO scan_items (scan_id, name, price) VALUES (?, ?, ?)",
            [(scan_id, item["name"], item["price"]) for item in result["items"]],
        )
        return True


def list_scans() -> list[dict]:
    # Leaves out the image blob and raw text so the list stays small
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, created_at, store, date, total, category FROM scans ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_scan(scan_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, created_at, store, date, total, category, raw_lines FROM scans WHERE id = ?",
            (scan_id,),
        ).fetchone()
        if row is None:
            return None
        items = conn.execute(
            "SELECT name, price FROM scan_items WHERE scan_id = ? ORDER BY id",
            (scan_id,),
        ).fetchall()
        rec = dict(row)
        rec["raw_lines"] = json.loads(rec["raw_lines"])
        rec["items"] = [dict(i) for i in items]
        return rec


def get_image(scan_id: int) -> sqlite3.Row | None:
    with get_conn() as conn:
        return conn.execute(
            "SELECT image, content_type FROM scans WHERE id = ?", (scan_id,)
        ).fetchone()


def get_budgets() -> dict[str, float]:
    with get_conn() as conn:
        rows = conn.execute("SELECT category, monthly_limit FROM budgets").fetchall()
        return {r["category"]: r["monthly_limit"] for r in rows}


def set_budgets(budgets: dict[str, float | None]) -> dict[str, float]:
    """Upsert the given limits; a None limit removes that category's budget."""
    with get_conn() as conn:
        for category, limit in budgets.items():
            if limit is None:
                conn.execute("DELETE FROM budgets WHERE category = ?", (category,))
            else:
                conn.execute(
                    """INSERT INTO budgets (category, monthly_limit) VALUES (?, ?)
                       ON CONFLICT(category) DO UPDATE SET monthly_limit = excluded.monthly_limit""",
                    (category, limit),
                )
    return get_budgets()

"""Things that must survive a restart: watchlists, alerts, saved backtests and what was read from annual reports."""
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

PATH = Path(__file__).resolve().parent.parent / "data" / "nivesh.db"


def _open() -> sqlite3.Connection:
    PATH.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(PATH, timeout=15)
    db.execute("CREATE TABLE IF NOT EXISTS items (kind TEXT, id TEXT, saved TEXT, body TEXT, PRIMARY KEY (kind, id))")
    return db


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def put(kind: str, body: Dict[str, Any], item_id: Optional[str] = None) -> Dict[str, Any]:
    """Save a new item, or change one while keeping its place in the list."""
    item_id = item_id or uuid.uuid4().hex[:12]
    with closing(_open()) as db, db:
        db.execute("INSERT INTO items VALUES (?, ?, ?, ?) ON CONFLICT (kind, id) DO UPDATE SET body = excluded.body",
                   (kind, item_id, now(), json.dumps(body)))
    return {**body, "id": item_id}


def get(kind: str, item_id: str) -> Optional[Dict[str, Any]]:
    with closing(_open()) as db:
        row = db.execute("SELECT saved, body FROM items WHERE kind = ? AND id = ?", (kind, item_id)).fetchone()
    return {**json.loads(row[1]), "id": item_id, "saved": row[0]} if row else None


def every(kind: str) -> List[Dict[str, Any]]:
    with closing(_open()) as db:
        rows = db.execute("SELECT id, saved, body FROM items WHERE kind = ? ORDER BY rowid", (kind,)).fetchall()
    return [{**json.loads(body), "id": item_id, "saved": saved} for item_id, saved, body in rows]


def remove(kind: str, item_id: str) -> bool:
    with closing(_open()) as db, db:
        return db.execute("DELETE FROM items WHERE kind = ? AND id = ?", (kind, item_id)).rowcount > 0

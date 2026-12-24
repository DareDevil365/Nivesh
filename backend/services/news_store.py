"""A small local archive of press headlines, so older news stays available and sources are asked less often."""
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Iterable, List

PATH = Path(__file__).resolve().parent.parent / "data" / "news.db"
FIELDS = ("url", "title", "source", "published")


def _open() -> sqlite3.Connection:
    PATH.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(PATH, timeout=15)
    # ticker is empty for stories collected from newspaper feeds, which are matched to a company when read
    db.execute("CREATE TABLE IF NOT EXISTS press (ticker TEXT, url TEXT, title TEXT, source TEXT, published TEXT, PRIMARY KEY (ticker, url))")
    db.execute("CREATE INDEX IF NOT EXISTS press_when ON press (ticker, published)")
    db.execute("CREATE TABLE IF NOT EXISTS searched (ticker TEXT, start TEXT, stop TEXT, PRIMARY KEY (ticker, start, stop))")
    return db


def save(ticker: str, items: Iterable[Dict[str, Any]]) -> None:
    with closing(_open()) as db, db:
        db.executemany("INSERT OR IGNORE INTO press VALUES (?, ?, ?, ?, ?)", [(ticker, *(i[f] for f in FIELDS)) for i in items])


def load(ticker: str, start: str, stop: str) -> List[Dict[str, Any]]:
    with closing(_open()) as db:
        rows = db.execute(
            "SELECT url, title, source, published FROM press WHERE ticker = ? AND published >= ? AND published < ?", (ticker, start, stop))
        return [dict(zip(FIELDS, row)) for row in rows]


def mark_searched(ticker: str, start: str, stop: str) -> None:
    with closing(_open()) as db, db:
        db.execute("INSERT OR IGNORE INTO searched VALUES (?, ?, ?)", (ticker, start, stop))


def was_searched(ticker: str, start: str, stop: str) -> bool:
    with closing(_open()) as db:
        return db.execute("SELECT 1 FROM searched WHERE ticker = ? AND start = ? AND stop = ?", (ticker, start, stop)).fetchone() is not None

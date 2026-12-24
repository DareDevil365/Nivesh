import sqlite3
import threading
import time
import json
import logging
from contextlib import closing
from pathlib import Path
from typing import Any, Optional, Dict
from collections import OrderedDict
import redis
from config import settings

logger = logging.getLogger(__name__)

class LRUCache:
    """Thread-safe in-memory LRU cache fallback."""
    def __init__(self, capacity: int = 1000):
        self.capacity = capacity
        self.cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()

    def get(self, key: str) -> Optional[Any]:
        if key not in self.cache:
            return None
        item = self.cache[key]
        if item["expires_at"] and time.time() > item["expires_at"]:
            del self.cache[key]
            return None
        self.cache.move_to_end(key)
        return item["value"]

    def set(self, key: str, value: Any, ttl: Optional[int] = None):
        expires_at = time.time() + ttl if ttl else None
        if key in self.cache:
            self.cache.move_to_end(key)
        self.cache[key] = {"value": value, "expires_at": expires_at}
        if len(self.cache) > self.capacity:
            self.cache.popitem(last=False)

class DiskCache:
    """
    Keeps fetched data in a file, so a restart does not download everything again. It is emptied when the code
    changes, because the shape of the data may have changed with it.
    """
    MAX_CHARS = 5_000_000

    def __init__(self, path: Path, version: str):
        self.path, self.lock = path, threading.Lock()
        path.parent.mkdir(exist_ok=True)
        with closing(self._open()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, expires REAL, body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS about (version TEXT)")
            if db.execute("SELECT version FROM about").fetchone() != (version,):
                db.execute("DELETE FROM cache")
                db.execute("DELETE FROM about")
                db.execute("INSERT INTO about VALUES (?)", (version,))
            db.execute("DELETE FROM cache WHERE expires < ?", (time.time(),))

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        return db

    def get(self, key: str) -> Optional[tuple]:
        """(value, seconds left), or None."""
        with closing(self._open()) as db:
            row = db.execute("SELECT expires, body FROM cache WHERE key = ?", (key,)).fetchone()
        left = row[0] - time.time() if row else 0
        return (json.loads(row[1]), left) if left > 0 else None

    def set(self, key: str, value: Any, ttl: int) -> None:
        try:
            body = json.dumps(value, allow_nan=False)
            if len(body) > self.MAX_CHARS or json.loads(body) != value:  # dates, tuples and number keys would come back changed
                return
        except (TypeError, ValueError):
            return
        with self.lock, closing(self._open()) as db, db:
            db.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?)", (key, time.time() + ttl, body))


def code_version() -> str:
    folder = Path(__file__).resolve().parent
    return str(max(f.stat().st_mtime for f in folder.glob("*.py")))


class CacheManager:
    """Unified cache manager reading Upstash Redis first with in-memory LRU cache fallback."""
    def __init__(self):
        self.lru = LRUCache(capacity=2000)
        self.disk: Optional[DiskCache] = None
        try:
            self.disk = DiskCache(Path(__file__).resolve().parent.parent / "data" / "cache.db", code_version())
        except (OSError, sqlite3.Error) as e:
            logger.warning("Fetched data will not be kept between restarts: %s", type(e).__name__)
        self.redis_client = None
        self.redis_error_count = 0
        
        if settings.UPSTASH_REDIS_URL and settings.UPSTASH_REDIS_TOKEN:
            try:
                # Format url for redis-py
                redis_url = settings.UPSTASH_REDIS_URL
                if not redis_url.startswith("redis://") and not redis_url.startswith("rediss://"):
                    redis_url = f"rediss://:{settings.UPSTASH_REDIS_TOKEN}@{redis_url.replace('https://', '')}:6379"
                
                self.redis_client = redis.Redis.from_url(redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
                logger.info("Connected to Upstash Redis cache shield.")
            except Exception as e:
                logger.warning(f"Could not connect to Redis ({e}). Falling back to in-memory LRU cache.")
                self.redis_client = None

    def get(self, key: str) -> Optional[Any]:
        # Try Redis first
        if self.redis_client:
            try:
                val = self.redis_client.get(key)
                if val:
                    return json.loads(val)
            except Exception as e:
                self.redis_error_count += 1
                if self.redis_error_count >= 2:
                    logger.warning("Disabling Redis client due to repeated connection errors. Using LRU cache.")
                    self.redis_client = None

        # Fallback to local LRU, then to what was saved before a restart
        value = self.lru.get(key)
        if value is None and self.disk:
            try:
                saved = self.disk.get(key)
            except (sqlite3.Error, ValueError):
                saved = None
            if saved:
                value = saved[0]
                self.lru.set(key, value, ttl=saved[1])
        return value

    def set(self, key: str, value: Any, ttl: Optional[int] = 900):
        # Write to local LRU
        self.lru.set(key, value, ttl=ttl)
        if self.disk and ttl and value is not None:
            try:
                self.disk.set(key, value, ttl)
            except sqlite3.Error as e:
                logger.info("Not saved to disk: %s", type(e).__name__)

        # Write to Redis if available
        if self.redis_client:
            try:
                serialized = json.dumps(value, default=str)
                if ttl:
                    self.redis_client.setex(key, ttl, serialized)
                else:
                    self.redis_client.set(key, serialized)
            except Exception as e:
                self.redis_error_count += 1
                if self.redis_error_count >= 2:
                    self.redis_client = None

    def set_permanent(self, key: str, value: Any):
        """Used for historical data (TTL = infinite)."""
        self.set(key, value, ttl=None)

cache_manager = CacheManager()

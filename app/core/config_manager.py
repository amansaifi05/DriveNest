"""SQLite account metadata and preferences. No credentials are stored here."""
import sqlite3
from contextlib import contextmanager

from app.models.account import Account
from app.utils.paths import db_file

_COLUMNS = ("remote", "provider", "label", "letter", "cache_mode", "auto_mount", "cache_max_gb")


class ConfigManager:
    def __init__(self, path=None):
        self.path = path or db_file()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS accounts(
                id INTEGER PRIMARY KEY AUTOINCREMENT, remote TEXT UNIQUE NOT NULL,
                provider TEXT NOT NULL, label TEXT NOT NULL, letter TEXT NOT NULL,
                cache_mode TEXT NOT NULL DEFAULT 'writes', auto_mount INTEGER NOT NULL DEFAULT 1,
                cache_max_gb INTEGER NOT NULL DEFAULT 10)""")
            # Upgrade databases created by version 0.1.
            if "cache_max_gb" not in {r[1] for r in c.execute("PRAGMA table_info(accounts)")}:
                c.execute("ALTER TABLE accounts ADD COLUMN cache_max_gb INTEGER NOT NULL DEFAULT 10")
            c.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    @contextmanager
    def _connect(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def accounts(self) -> list[Account]:
        with self._connect() as c:
            rows = c.execute("SELECT * FROM accounts ORDER BY letter").fetchall()
        return [Account(**{**dict(r), "auto_mount": bool(r["auto_mount"])}) for r in rows]

    def save(self, a: Account) -> Account:
        a.validate()
        if any(o.letter == a.letter and o.id != a.id for o in self.accounts()):
            raise ValueError(f"{a.letter}: is already assigned to another account.")
        values = [getattr(a, k) for k in _COLUMNS]
        with self._connect() as c:
            if a.id is None:
                marks = ",".join("?" * len(_COLUMNS))
                cur = c.execute(f"INSERT INTO accounts({','.join(_COLUMNS)}) VALUES({marks})", values)
                a.id = cur.lastrowid
            else:
                sets = ",".join(f"{k}=?" for k in _COLUMNS)
                c.execute(f"UPDATE accounts SET {sets} WHERE id=?", [*values, a.id])
        return a

    def remove(self, account_id: int) -> None:
        with self._connect() as c:
            c.execute("DELETE FROM accounts WHERE id=?", (account_id,))

    def get(self, key: str, default: str = "") -> str:
        with self._connect() as c:
            row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set(self, key: str, value) -> None:
        with self._connect() as c:
            c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (key, str(value)))

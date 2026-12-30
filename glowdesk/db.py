import sqlite3
from contextlib import contextmanager

from . import config


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args)]


def one(c, sql, args=()):
    r = c.execute(sql, args).fetchone()
    return dict(r) if r else None


def insert(c, table, **values):
    cols = ",".join(values)
    marks = ",".join("?" * len(values))
    return c.execute(f"INSERT INTO {table}({cols}) VALUES({marks})", list(values.values())).lastrowid


def update(c, table, row_id, **values):
    sets = ",".join(f"{k}=?" for k in values)
    c.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*values.values(), row_id])


def migrate():
    """Apply every migrations/*.sql file that has not run yet, in name order."""
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations(name TEXT PRIMARY KEY, applied_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        for path in sorted((config.ROOT / "migrations").glob("*.sql")):
            if path.name not in done:
                sql = path.read_text(encoding="utf-8")
                conn.executescript(f"BEGIN;\n{sql}\nINSERT INTO schema_migrations(name) VALUES('{path.name}');\nCOMMIT;")
    finally:
        conn.close()

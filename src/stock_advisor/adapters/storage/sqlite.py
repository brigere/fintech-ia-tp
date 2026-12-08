"""SQLite storage. One short-lived connection per operation, so any thread can call it."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter

from ...domain.models import Bar, Decision, Lot, NewsItem, Profile

SCHEMA = """
CREATE TABLE IF NOT EXISTS lots (
    ticker TEXT NOT NULL, quantity REAL NOT NULL, entry_price REAL NOT NULL, acquired TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS prices (
    ticker TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, bars TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, key TEXT NOT NULL, model TEXT NOT NULL,
    data TEXT NOT NULL, UNIQUE (ticker, key, model)
);
CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
"""
BARS = TypeAdapter(list[Bar])


class SqliteRepository:
    def __init__(self, path: str | Path) -> None:
        self.path = path
        with closing(sqlite3.connect(path)) as connection:
            connection.executescript(SCHEMA)

    def _query(self, sql: str, parameters: tuple = ()) -> list[tuple]:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            return connection.execute(sql, parameters).fetchall()

    def load_lots(self) -> list[Lot]:
        rows = self._query("SELECT ticker, quantity, entry_price, acquired FROM lots ORDER BY rowid")
        return [Lot(ticker=t, quantity=q, entry_price=p, acquired=a) for t, q, p, a in rows]

    def save_lots(self, lots: list[Lot]) -> None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("DELETE FROM lots")
            connection.executemany(
                "INSERT INTO lots VALUES (?, ?, ?, ?)",
                [(x.ticker, x.quantity, x.entry_price, x.acquired.isoformat()) for x in lots],
            )

    def load_profile(self) -> Profile:
        rows = self._query("SELECT data FROM profile")
        return Profile.model_validate_json(rows[0][0]) if rows else Profile()

    def save_profile(self, profile: Profile) -> None:
        self._query("INSERT OR REPLACE INTO profile VALUES (1, ?)", (profile.model_dump_json(),))

    def load_prices(self, ticker: str) -> tuple[datetime, list[Bar]] | None:
        rows = self._query("SELECT fetched_at, bars FROM prices WHERE ticker = ?", (ticker,))
        if not rows:
            return None
        return datetime.fromisoformat(rows[0][0]), BARS.validate_json(rows[0][1])

    def save_prices(self, ticker: str, fetched_at: datetime, bars: list[Bar]) -> None:
        self._query(
            "INSERT OR REPLACE INTO prices VALUES (?, ?, ?)",
            (ticker, fetched_at.isoformat(), BARS.dump_json(bars).decode()),
        )

    def find_news(self, ticker: str, key: str, model: str) -> NewsItem | None:
        rows = self._query(
            "SELECT id, data FROM news WHERE ticker = ? AND key = ? AND model = ?",
            (ticker, key, model),
        )
        if not rows:
            return None
        return NewsItem.model_validate_json(rows[0][1]).model_copy(update={"id": rows[0][0]})

    def save_news(self, key: str, item: NewsItem) -> NewsItem:
        self._query(
            "INSERT INTO news (ticker, key, model, data) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (ticker, key, model) DO UPDATE SET data = excluded.data",
            (item.ticker, key, item.model, item.model_dump_json()),
        )
        return self.find_news(item.ticker, key, item.model)

    def log_decision(self, decision: Decision) -> None:
        self._query("INSERT INTO decisions (data) VALUES (?)", (decision.model_dump_json(),))

    def decisions(self) -> list[Decision]:
        rows = self._query("SELECT data FROM decisions ORDER BY id")
        return [Decision.model_validate_json(row[0]) for row in rows]

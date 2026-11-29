from __future__ import annotations

import datetime as dt
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from src.config import RuntimeConfig


SCHEMA_SQL_PATH = Path(__file__).resolve().parent.parent / "schema" / "001_initial.sql"


class DB:
    def __init__(self, cfg: RuntimeConfig) -> None:
        self.cfg = cfg
        self.is_sqlite = cfg.uses_sqlite

    @contextmanager
    def connect(self) -> Iterator[Any]:
        if self.is_sqlite:
            conn = sqlite3.connect(self.cfg.sqlite_path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()
        else:
            with psycopg.connect(self.cfg.database_url, row_factory=dict_row) as conn:
                yield conn

    def init_schema(self) -> None:
        if self.is_sqlite:
            self._init_sqlite_schema()
        else:
            self._init_postgres_schema()

    def _init_postgres_schema(self) -> None:
        sql = SCHEMA_SQL_PATH.read_text()
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
            conn.commit()

    def _init_sqlite_schema(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS jobs (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            region_code     TEXT NOT NULL,
            city            TEXT NOT NULL,
            city_lat        REAL NOT NULL,
            city_lng        REAL NOT NULL,
            search_term     TEXT NOT NULL,
            status          TEXT NOT NULL DEFAULT 'pending',
            started_at      TEXT,
            completed_at    TEXT,
            pages_fetched   INTEGER DEFAULT 0,
            results_count   INTEGER DEFAULT 0,
            error           TEXT,
            UNIQUE (region_code, city, search_term)
        );
        CREATE TABLE IF NOT EXISTS firms (
            place_id          TEXT PRIMARY KEY,
            state             TEXT,
            name              TEXT,
            formatted_address TEXT,
            phone             TEXT,
            website           TEXT,
            rating            REAL,
            review_count      INTEGER,
            latitude          REAL,
            longitude         REAL,
            types             TEXT,
            primary_type      TEXT,
            business_status   TEXT,
            discovery_terms   TEXT,
            discovery_cities  TEXT,
            first_seen_at     TEXT,
            last_updated_at   TEXT
        );
        CREATE TABLE IF NOT EXISTS api_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp       TEXT NOT NULL,
            job_id          INTEGER,
            page_num        INTEGER,
            results_count   INTEGER,
            status_code     INTEGER,
            error           TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
        CREATE INDEX IF NOT EXISTS idx_jobs_region ON jobs(region_code);
        CREATE INDEX IF NOT EXISTS idx_firms_state ON firms(state);
        CREATE INDEX IF NOT EXISTS idx_firms_rating ON firms(rating DESC);
        """
        with self.connect() as conn:
            conn.executescript(ddl)
            conn.commit()

    def p(self, n: int = 1) -> str:
        marker = "?" if self.is_sqlite else "%s"
        return ", ".join([marker] * n)

    def seed_jobs(
        self, region_code: str, cities: list[dict], terms: list[str]
    ) -> int:
        inserted = 0
        with self.connect() as conn:
            cur = conn.cursor()
            for city in cities:
                for term in terms:
                    try:
                        if self.is_sqlite:
                            cur.execute(
                                "INSERT INTO jobs "
                                "(region_code, city, city_lat, city_lng, search_term) "
                                "VALUES (?, ?, ?, ?, ?)",
                                (region_code, city["name"],
                                 city["lat"], city["lng"], term),
                            )
                        else:
                            cur.execute(
                                "INSERT INTO jobs "
                                "(region_code, city, city_lat, city_lng, search_term) "
                                "VALUES (%s, %s, %s, %s, %s) "
                                "ON CONFLICT (region_code, city, search_term) DO NOTHING",
                                (region_code, city["name"],
                                 city["lat"], city["lng"], term),
                            )
                        if (cur.rowcount or 0) > 0:
                            inserted += 1
                    except sqlite3.IntegrityError:
                        pass
            conn.commit()
        return inserted

    def pending_jobs(self, region_code: str) -> list[dict]:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"SELECT id, city, city_lat, city_lng, search_term "
                f"FROM jobs "
                f"WHERE region_code = {self.p()} "
                f"AND status IN ('pending', 'failed', 'running') "
                f"ORDER BY id",
                (region_code,),
            )
            rows = cur.fetchall()
            return [dict(r) for r in rows]

    def mark_job_running(self, job_id: int) -> None:
        now = _utcnow_iso()
        with self.connect() as conn:
            conn.cursor().execute(
                f"UPDATE jobs SET status = 'running', started_at = {self.p()} "
                f"WHERE id = {self.p()}",
                (now, job_id),
            )
            conn.commit()

    def mark_job_done(
        self, job_id: int, pages_fetched: int, results_count: int
    ) -> None:
        now = _utcnow_iso()
        with self.connect() as conn:
            conn.cursor().execute(
                f"UPDATE jobs SET status = 'done', completed_at = {self.p()}, "
                f"pages_fetched = {self.p()}, results_count = {self.p()}, "
                f"error = NULL WHERE id = {self.p()}",
                (now, pages_fetched, results_count, job_id),
            )
            conn.commit()

    def mark_job_failed(self, job_id: int, error: str) -> None:
        with self.connect() as conn:
            conn.cursor().execute(
                f"UPDATE jobs SET status = 'failed', error = {self.p()} "
                f"WHERE id = {self.p()}",
                (error[:1000], job_id),
            )
            conn.commit()

    def log_api_call(
        self, job_id: int | None, page_num: int | None,
        results_count: int | None, status_code: int | None,
        error: str | None = None,
    ) -> None:
        now = _utcnow_iso()
        with self.connect() as conn:
            conn.cursor().execute(
                f"INSERT INTO api_log "
                f"(timestamp, job_id, page_num, results_count, status_code, error) "
                f"VALUES ({self.p(6)})",
                (now, job_id, page_num, results_count, status_code,
                 (error[:500] if error else None)),
            )
            conn.commit()

    def upsert_firm(
        self, place: dict, state: str, search_term: str, city: str
    ) -> bool:
        place_id = place.get("id")
        if not place_id:
            return False

        name = (place.get("displayName") or {}).get("text")
        address = place.get("formattedAddress")
        phone = (place.get("internationalPhoneNumber")
                 or place.get("nationalPhoneNumber"))
        website = place.get("websiteUri")
        rating = place.get("rating")
        reviews = place.get("userRatingCount")
        loc = place.get("location") or {}
        lat = loc.get("latitude")
        lng = loc.get("longitude")
        types = json.dumps(place.get("types") or [])
        primary = place.get("primaryType")
        biz_status = place.get("businessStatus")
        now = _utcnow_iso()

        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"SELECT discovery_terms, discovery_cities FROM firms "
                f"WHERE place_id = {self.p()}",
                (place_id,),
            )
            row = cur.fetchone()
            existing = dict(row) if row else None

            if existing is None:
                cur.execute(
                    f"INSERT INTO firms ("
                    f"place_id, state, name, formatted_address, phone, website, "
                    f"rating, review_count, latitude, longitude, "
                    f"types, primary_type, business_status, "
                    f"discovery_terms, discovery_cities, "
                    f"first_seen_at, last_updated_at"
                    f") VALUES ({self.p(17)})",
                    (place_id, state, name, address, phone, website,
                     rating, reviews, lat, lng,
                     types, primary, biz_status,
                     search_term, city, now, now),
                )
                conn.commit()
                return True

            new_terms = _join_unique(existing["discovery_terms"], search_term)
            new_cities = _join_unique(existing["discovery_cities"], city)
            cur.execute(
                f"UPDATE firms SET "
                f"discovery_terms = {self.p()}, "
                f"discovery_cities = {self.p()}, "
                f"last_updated_at = {self.p()}, "
                f"rating = COALESCE({self.p()}, rating), "
                f"review_count = COALESCE({self.p()}, review_count), "
                f"phone = COALESCE({self.p()}, phone), "
                f"website = COALESCE({self.p()}, website) "
                f"WHERE place_id = {self.p()}",
                (new_terms, new_cities, now, rating, reviews,
                 phone, website, place_id),
            )
            conn.commit()
            return False

    def job_status_summary(self, region_code: str) -> dict[str, int]:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"SELECT status, COUNT(*) AS n FROM jobs "
                f"WHERE region_code = {self.p()} GROUP BY status",
                (region_code,),
            )
            return {dict(r)["status"]: dict(r)["n"] for r in cur.fetchall()}

    def firm_count(self, state: str | None = None) -> int:
        with self.connect() as conn:
            cur = conn.cursor()
            if state:
                cur.execute(
                    f"SELECT COUNT(*) AS n FROM firms WHERE state = {self.p()}",
                    (state,),
                )
            else:
                cur.execute("SELECT COUNT(*) AS n FROM firms")
            row = dict(cur.fetchone())
            return row["n"]


def _utcnow_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _join_unique(existing: str | None, new_value: str) -> str:
    items = [s for s in (existing or "").split(";") if s]
    if new_value not in items:
        items.append(new_value)
    return ";".join(items)

# places-discovery

A resumable, region-configurable pipeline that discovers businesses via the
Google Places API (New) and lands them in a deduplicated dataset. Runs
identically on Colab (dev), as a local script, or as a Render cron job
(production). Backed by Postgres in production, SQLite for local work — same
code path, picked at runtime from env vars.

## Features

- **Resumable job queue.** Every `(region, city, search_term)` is a row in a
  jobs table. Interrupted runs continue where they stopped; nothing is
  re-fetched or double-charged.
- **Dual-backend storage.** `DATABASE_URL` → Postgres. `SQLITE_PATH` → SQLite.
  Business logic is backend-agnostic.
- **Idempotent dedup.** Firms are keyed on `place_id`. A firm found by several
  queries lands as one row with the union of its discovery contexts.
- **Region config as data.** New regions are JSON files, not code changes.
- **Session budget cap.** `SESSION_MAX_CALLS` enforces a hard ceiling on API
  spend per run.
- **Docker + Render blueprint.** One commit to GitHub, one blueprint apply,
  one trigger — the pipeline runs end-to-end on managed infra.

```

## Quick start

```bash
git clone https://github.com/<user>/places-discovery.git
cd places-discovery
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env         # fill in the placeholders
python -m scripts.run_all    # processes every region in regions/
```

## Sample output

A row from the `firms` table after a run (full sample in
[`samples/firms_sample.csv`](samples/firms_sample.csv)):

| place_id | state | name | address | rating | discovery_terms |
|---|---|---|---|---:|---|
| ChIJExamplePlaceId000001 | FL | Example Law Partners | 100 Sample St, Miami, FL 33101 | 4.8 | personal injury lawyer;car accident lawyer |
| ChIJExamplePlaceId000003 | FL | Fictional Trial Lawyers PA | 300 Mock Blvd, Orlando, FL 32801 | 4.9 | injury law firm;trial lawyers;plaintiff law firm |
| ChIJExamplePlaceId000007 | TX | Mock Legal Group of Austin | 700 Example Way, Austin, TX 78701 | 4.8 | motorcycle accident lawyer;personal injury lawyer |

Note the semicolon-joined `discovery_terms`: when the same firm is returned
by multiple queries, discovery contexts merge into one row instead of
duplicating.

A row from `jobs` showing the resumable queue
([`samples/jobs_sample.csv`](samples/jobs_sample.csv)):

| id | region_code | city | search_term | status | results_count |
|---:|---|---|---|---|---:|
| 1 | FL | Miami | personal injury lawyer | done | 20 |
| 10 | GA | Savannah | medical malpractice attorney | pending | 0 |

## Schema (SQLite)

Short version in [`samples/schema_example.sql`](samples/schema_example.sql);
the full production DDL is in [`schema/001_initial.sql`](schema/001_initial.sql).

```sql
CREATE TABLE firms (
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
    discovery_terms   TEXT,
    discovery_cities  TEXT,
    first_seen_at     TEXT,
    last_updated_at   TEXT
);

CREATE TABLE jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    region_code     TEXT NOT NULL,
    city            TEXT NOT NULL,
    search_term     TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    results_count   INTEGER DEFAULT 0,
    UNIQUE (region_code, city, search_term)
);
```

## Adding a region

Drop a JSON file into `regions/`:

```json
{
  "code": "CA",
  "name": "California",
  "db_filename": "ca.sqlite",
  "csv_filename": "ca_firms.csv",
  "search_radius_meters": 50000,
  "max_api_calls": 400,
  "search_terms": ["personal injury lawyer", "car accident lawyer"],
  "cities": [
    {"name": "Los Angeles", "lat": 34.0522, "lng": -118.2437},
    {"name": "San Francisco", "lat": 37.7749, "lng": -122.4194}
  ]
}
```

That's the entire change. No code edit.

## Deployment

The repo ships a `Dockerfile` and `render.yaml` that together define a
scheduled job running `scripts/run_all.py`. Push to GitHub, apply the
blueprint in Render, set `GOOGLE_MAPS_API_KEY` and `DATABASE_URL` in the
service environment, trigger from the dashboard.

## Repo layout

```
places-discovery/
├── Dockerfile
├── render.yaml
├── requirements.txt
├── .env.example
├── schema/001_initial.sql
├── regions/{florida,texas,georgia}.json
├── samples/{schema_example.sql,firms_sample.csv,jobs_sample.csv}
├── notebooks/notebook.ipynb
├── src/{config,db,places_client,phase1}.py
└── scripts/{run_phase1,run_all}.py
```

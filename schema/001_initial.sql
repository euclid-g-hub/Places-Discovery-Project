CREATE TABLE IF NOT EXISTS jobs (
    id              BIGSERIAL PRIMARY KEY,
    region_code     TEXT NOT NULL,
    city            TEXT NOT NULL,
    city_lat        DOUBLE PRECISION NOT NULL,
    city_lng        DOUBLE PRECISION NOT NULL,
    search_term     TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    pages_fetched   INTEGER NOT NULL DEFAULT 0,
    results_count   INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    UNIQUE (region_code, city, search_term)
);

CREATE INDEX IF NOT EXISTS idx_jobs_status  ON jobs (status);
CREATE INDEX IF NOT EXISTS idx_jobs_region  ON jobs (region_code);

CREATE TABLE IF NOT EXISTS firms (
    place_id          TEXT PRIMARY KEY,
    state             TEXT,
    name              TEXT,
    formatted_address TEXT,
    phone             TEXT,
    website           TEXT,
    rating            DOUBLE PRECISION,
    review_count      INTEGER,
    latitude          DOUBLE PRECISION,
    longitude         DOUBLE PRECISION,
    types             JSONB,
    primary_type      TEXT,
    business_status   TEXT,
    discovery_terms   TEXT,
    discovery_cities  TEXT,
    first_seen_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_firms_state   ON firms (state);
CREATE INDEX IF NOT EXISTS idx_firms_rating  ON firms (rating DESC);

CREATE TABLE IF NOT EXISTS api_log (
    id              BIGSERIAL PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    job_id          BIGINT REFERENCES jobs(id) ON DELETE SET NULL,
    page_num        INTEGER,
    results_count   INTEGER,
    status_code     INTEGER,
    error           TEXT
);

CREATE INDEX IF NOT EXISTS idx_api_log_timestamp ON api_log (timestamp DESC);

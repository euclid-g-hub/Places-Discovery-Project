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

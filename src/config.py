from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()


REPO_ROOT = Path(__file__).resolve().parent.parent
REGIONS_DIR = REPO_ROOT / "regions"


@dataclass(frozen=True)
class RuntimeConfig:
    google_maps_api_key: str
    database_url: str | None
    sqlite_path: str | None
    region_name: str
    session_max_calls_override: int | None

    @property
    def uses_sqlite(self) -> bool:
        return self.sqlite_path is not None and self.database_url is None


@dataclass(frozen=True)
class RegionConfig:
    code: str
    name: str
    db_filename: str
    csv_filename: str
    search_radius_meters: int
    max_api_calls: int
    search_terms: list[str]
    cities: list[dict[str, Any]]

    @classmethod
    def from_file(cls, path: Path) -> "RegionConfig":
        with path.open() as f:
            data = json.load(f)
        required = {
            "code", "name", "db_filename", "csv_filename",
            "search_radius_meters", "max_api_calls",
            "search_terms", "cities",
        }
        missing = required - set(data.keys())
        if missing:
            raise ValueError(f"Region {path.name} missing keys: {sorted(missing)}")
        for city in data["cities"]:
            if not {"name", "lat", "lng"} <= set(city.keys()):
                raise ValueError(f"City entry missing name/lat/lng: {city}")
        return cls(**{k: data[k] for k in required})


def load_runtime() -> RuntimeConfig:
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_MAPS_API_KEY not set")
    db_url = os.environ.get("DATABASE_URL") or None
    sqlite_path = os.environ.get("SQLITE_PATH") or None
    if not db_url and not sqlite_path:
        raise RuntimeError("Set either DATABASE_URL or SQLITE_PATH")
    region = os.environ.get("REGION", "florida")
    override = os.environ.get("SESSION_MAX_CALLS")
    return RuntimeConfig(
        google_maps_api_key=key,
        database_url=db_url,
        sqlite_path=sqlite_path,
        region_name=region,
        session_max_calls_override=int(override) if override else None,
    )


def load_region(region_name: str) -> RegionConfig:
    path = REGIONS_DIR / f"{region_name}.json"
    if not path.exists():
        available = [p.stem for p in REGIONS_DIR.glob("*.json")]
        raise FileNotFoundError(
            f"Region '{region_name}' not found. Available: {sorted(available)}"
        )
    return RegionConfig.from_file(path)

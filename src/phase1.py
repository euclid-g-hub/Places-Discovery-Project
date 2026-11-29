from __future__ import annotations

import time
from dataclasses import dataclass

from src.config import RegionConfig, RuntimeConfig, load_region, load_runtime
from src.db import DB
from src.places_client import PlacesClient


COST_PER_CALL_USD = 0.030
SLEEP_BETWEEN_JOBS = 0.3


@dataclass
class SessionReport:
    region: str
    jobs_completed: int
    jobs_failed: int
    new_firms: int
    api_calls: int

    @property
    def estimated_cost_usd(self) -> float:
        return self.api_calls * COST_PER_CALL_USD

    def pretty(self) -> str:
        return (
            f"=== Session summary ({self.region}) ===\n"
            f"Jobs completed:   {self.jobs_completed}\n"
            f"Jobs failed:      {self.jobs_failed}\n"
            f"New firms added:  {self.new_firms}\n"
            f"API calls:        {self.api_calls}\n"
            f"Estimated cost:   ${self.estimated_cost_usd:.2f}"
        )


def run(
    region_name: str | None = None,
    *,
    runtime: RuntimeConfig | None = None,
) -> SessionReport:
    cfg = runtime or load_runtime()
    region_name = region_name or cfg.region_name
    region = load_region(region_name)

    cap = cfg.session_max_calls_override or region.max_api_calls
    db = DB(cfg)
    db.init_schema()

    newly_seeded = db.seed_jobs(region.code, region.cities, region.search_terms)
    print(f"Region: {region.name} ({region.code})")
    print(f"Backend: {'SQLite' if db.is_sqlite else 'Postgres'}")
    print(f"Newly seeded jobs: {newly_seeded}")

    pending = db.pending_jobs(region.code)
    total = len(pending)
    if total == 0:
        print("No pending jobs. Region is fully processed.")
        return SessionReport(region.name, 0, 0, 0, 0)

    print(f"{total} jobs to run. Cap: {cap} API calls this session.\n")

    client = PlacesClient(cfg.google_maps_api_key)

    api_calls = 0
    jobs_done = 0
    jobs_failed = 0
    new_firms = 0

    for i, job in enumerate(pending, start=1):
        if api_calls >= cap:
            print(f"\nHit cap={cap}. Stopping cleanly; re-run to continue.")
            break

        db.mark_job_running(job["id"])

        try:
            pages_fetched = 0
            results_total = 0
            for page_num, places, _raw in client.fetch_all_pages(
                job["search_term"],
                job["city_lat"],
                job["city_lng"],
                region.search_radius_meters,
            ):
                api_calls += 1
                pages_fetched += 1
                results_total += len(places)

                for p in places:
                    if db.upsert_firm(p, region.code, job["search_term"], job["city"]):
                        new_firms += 1

                db.log_api_call(job["id"], page_num, len(places), 200)

                if api_calls >= cap:
                    break

            db.mark_job_done(job["id"], pages_fetched, results_total)
            jobs_done += 1

            print(
                f"[{i:>3}/{total}] {job['city']:<20} | "
                f"{job['search_term']:<32} | "
                f"{results_total:>2} results | {pages_fetched}p | "
                f"~${api_calls * COST_PER_CALL_USD:.2f}"
            )

        except Exception as e:
            err = str(e)[:300]
            db.mark_job_failed(job["id"], err)
            db.log_api_call(job["id"], None, 0, None, err)
            jobs_failed += 1
            print(f"[{i:>3}/{total}] FAILED {job['city']} / "
                  f"{job['search_term']}: {err[:100]}")

        time.sleep(SLEEP_BETWEEN_JOBS)

    report = SessionReport(
        region=region.name,
        jobs_completed=jobs_done,
        jobs_failed=jobs_failed,
        new_firms=new_firms,
        api_calls=api_calls,
    )
    print()
    print(report.pretty())
    return report

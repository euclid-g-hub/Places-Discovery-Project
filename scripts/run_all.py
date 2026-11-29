from __future__ import annotations

import sys
from dataclasses import replace

from src.config import REGIONS_DIR, load_runtime
from src.phase1 import COST_PER_CALL_USD, run


def main() -> int:
    cfg = load_runtime()
    session_budget = cfg.session_max_calls_override

    region_files = sorted(REGIONS_DIR.glob("*.json"))
    if not region_files:
        print("No region JSON files found in regions/.", file=sys.stderr)
        return 1

    region_names = [p.stem for p in region_files]
    print(f"Backend: {'SQLite' if cfg.uses_sqlite else 'Postgres'}")
    print(f"Regions ({len(region_names)}): {region_names}")
    if session_budget is not None:
        print(f"Session budget: {session_budget} API calls "
              f"(~${session_budget * COST_PER_CALL_USD:.2f})")
    else:
        print("No session-wide cap set.")

    total_calls = 0
    total_firms = 0
    total_failed = 0
    stopped_early = False

    for region_name in region_names:
        if session_budget is not None and total_calls >= session_budget:
            print(f"\n>>> Session budget exhausted "
                  f"({total_calls}/{session_budget}). Skipping remaining regions.")
            stopped_early = True
            break

        print(f"\n{'=' * 64}\nREGION: {region_name}\n{'=' * 64}")

        if session_budget is not None:
            remaining = session_budget - total_calls
            region_cfg = replace(cfg, session_max_calls_override=remaining)
        else:
            region_cfg = cfg

        try:
            report = run(region_name=region_name, runtime=region_cfg)
        except Exception as e:
            print(f"!!! Region {region_name} crashed: {e}", file=sys.stderr)
            total_failed += 1
            continue

        total_calls += report.api_calls
        total_firms += report.new_firms
        total_failed += report.jobs_failed

    print(f"\n{'=' * 64}\nSESSION TOTAL\n{'=' * 64}")
    print(f"API calls:       {total_calls}")
    print(f"New firms:       {total_firms}")
    print(f"Jobs failed:     {total_failed}")
    print(f"Estimated cost:  ${total_calls * COST_PER_CALL_USD:.2f}")
    if stopped_early:
        print("Stopped early (budget cap). Trigger another run to continue.")

    return 0 if total_failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())

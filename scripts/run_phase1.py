from __future__ import annotations

import argparse
import sys
from dataclasses import replace

from src.config import load_runtime
from src.phase1 import run


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region")
    parser.add_argument("--max-calls", type=int)
    args = parser.parse_args()

    cfg = load_runtime()
    if args.max_calls is not None:
        cfg = replace(cfg, session_max_calls_override=args.max_calls)

    report = run(region_name=args.region, runtime=cfg)
    return 0 if report.jobs_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

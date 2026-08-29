"""CLI for the upstream-source harvester.

    python -m iiag_clawbot.sources.run world_bank --limit 100   # validation slice
    python -m iiag_clawbot.sources.run world_bank --full        # everything
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from ..config import Config
from .countries import african_iso2, iso2_to_iso3
from .registry import SOURCES, get_factory


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="IIAG upstream-source harvester")
    ap.add_argument("source", help="source key (e.g. world_bank) or 'list'")
    ap.add_argument("--limit", type=int, default=None,
                    help="validation slice: only fetch the first N catalog series")
    ap.add_argument("--full", action="store_true", help="fetch the entire catalog")
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout)])
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.source == "list":
        impl = sum(1 for _, _, ad in SOURCES.values() if ad)
        for k, (disp, fam, ad) in SOURCES.items():
            print(f"  {k:16s} {fam:13s} {'IMPL' if ad else 'todo':4s}  {disp}")
        print(f"\n  {impl}/{len(SOURCES)} adapters implemented")
        return 0

    cfg = Config()
    if args.out:
        cfg.out_dir = Path(args.out)
    cfg.concurrency = args.concurrency
    out_root = cfg.out_dir / "sources"
    iso2 = african_iso2(cfg.raw_dir)
    log = logging.getLogger("iiag.sources.run")
    log.info("African countries: %d (%s)", len(iso2), ",".join(sorted(iso2)))

    factory = get_factory(args.source)
    adapter = factory(out_root, iso2, cfg)
    if hasattr(adapter, "set_iso3"):
        iso3 = set(iso2_to_iso3(iso2, out_root / "_iso3_map.json").values())
        adapter.set_iso3(iso3)
    limit = None if args.full else args.limit  # bulk/full sources fetch all by default
    rep = adapter.run(limit=limit)

    print("\n=== COVERAGE REPORT ===")
    print(json.dumps({
        "source": rep.source, "catalog_total": rep.catalog_total,
        "attempted": rep.attempted, "captured_ok": rep.captured_ok,
        "captured_empty": rep.captured_empty, "errors": rep.errors,
        "total_observations": rep.total_observations,
        "coverage_pct_of_attempted": round(
            100 * (rep.captured_ok + rep.captured_empty) / max(rep.attempted, 1), 2),
        "notes": rep.notes,
    }, indent=2))
    print(f"\nReport : {out_root / rep.source / 'coverage_report.json'}")
    print(f"Raw    : {out_root / rep.source / 'raw'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""CLI entrypoint: `python -m iiag_clawbot` or `iiag-clawbot`."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .config import Config
from .graph import Resources, build_graph
from .manifest import Manifest
from .session import BrowserSession


def _setup_logging(cfg: Config) -> None:
    cfg.ensure_dirs()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(cfg.log_path)],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def build_config(args: argparse.Namespace) -> Config:
    cfg = Config()
    if args.out:
        cfg.out_dir = Path(args.out)
    cfg.concurrency = args.concurrency
    cfg.headless = not args.headful
    cfg.force = args.force
    if args.no_api:
        cfg.harvest_api = False
    if args.api_only:
        cfg.harvest_files = False
        cfg.harvest_api = True
    if args.langs:
        cfg.langs = [s.strip().upper() for s in args.langs.split(",")]
    return cfg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="IIAG clawbot — systematic data harvester")
    ap.add_argument("--out", help="output dir (default /mnt/projects/dev/iiag/data)")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--headful", action="store_true", help="show the browser")
    ap.add_argument("--force", action="store_true", help="ignore manifest, re-download")
    ap.add_argument("--no-api", action="store_true", help="skip the /svc/ JSON sweep")
    ap.add_argument("--api-only", action="store_true", help="only harvest the API")
    ap.add_argument("--langs", help="comma list e.g. EN,FR,AR,PT")
    args = ap.parse_args(argv)

    cfg = build_config(args)
    _setup_logging(cfg)
    log = logging.getLogger("iiag.cli")
    log.info("starting clawbot | files=%s api=%s force=%s",
             cfg.harvest_files, cfg.harvest_api, cfg.force)

    manifest = Manifest(cfg.manifest_path)
    with BrowserSession(cfg) as session:
        res = Resources(cfg=cfg, session=session, manifest=manifest)
        app = build_graph(res)
        final = app.invoke({}, config={"recursion_limit": 50})

    summary = final.get("summary", manifest.summary())
    print("\n=== HARVEST SUMMARY ===")
    print(json.dumps(summary, indent=2))
    print(f"\nManifest : {cfg.manifest_path}")
    print(f"Raw files: {cfg.raw_dir}")
    print(f"Extracted: {cfg.extracted_dir}")
    return 0 if not summary.get("unverified") else 1


if __name__ == "__main__":
    raise SystemExit(main())

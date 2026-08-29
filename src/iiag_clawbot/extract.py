"""Post-processing: unpack the CSV dataset bundle and emit a tidy long table.

Outputs are first-class artifacts of the pipeline (a graph node), not a side
script. Best-effort and defensive: a parsing hiccup never fails the harvest.
"""
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

from .config import Config

log = logging.getLogger("iiag.extract")


def unpack_dataset(cfg: Config) -> list[str]:
    """Unzip every harvested .zip under raw/ into extracted/."""
    written: list[str] = []
    for zp in cfg.raw_dir.rglob("*.zip"):
        try:
            with zipfile.ZipFile(zp) as z:
                z.extractall(cfg.extracted_dir)
                written.extend(z.namelist())
            log.info("unpacked %s (%d members)", zp.name, len(written))
        except Exception as e:
            log.warning("unpack failed for %s: %s", zp.name, e)
    return written


def normalize_long(cfg: Config) -> str | None:
    """Melt the canonical Scores CSV into long format: one row per
    (country, measure, year, score). Defensive about column layout."""
    try:
        import pandas as pd
    except Exception:
        return None
    scores = list(cfg.extracted_dir.rglob("*Scores.csv"))
    scores = [p for p in scores if "Composite" not in p.name] or scores
    if not scores:
        return None
    src = scores[0]
    try:
        df = pd.read_csv(src)
    except Exception as e:
        log.warning("could not read %s: %s", src.name, e)
        return None

    year_cols = [c for c in df.columns if str(c).strip().isdigit()]
    id_cols = [c for c in df.columns if c not in year_cols]
    if not year_cols:
        out = cfg.extracted_dir / "iiag_scores_clean.csv"
        df.to_csv(out, index=False)
        return str(out)
    long = df.melt(id_vars=id_cols, value_vars=year_cols,
                   var_name="year", value_name="score")
    long["year"] = long["year"].astype(str).str.strip()
    out = cfg.extracted_dir / "iiag_scores_long.csv"
    long.to_csv(out, index=False)
    log.info("normalized -> %s (%d rows)", out.name, len(long))
    return str(out)

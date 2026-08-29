"""Adapter contract + completeness reconciliation primitives.

Every source adapter implements the same three-step contract so completeness is
provable uniformly:

    discover_catalog()  -> the full list of series the source claims to publish
    fetch_all(catalog)  -> pull every series for the 54 countries; record what landed
    reconcile(...)      -> captured-vs-catalog coverage matrix + explicit gap list

`CoverageReport` is the audit artifact: it makes any miss visible with a reason,
which is the whole point of this exercise.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

log = logging.getLogger("iiag.sources")


@dataclass
class SeriesResult:
    series_id: str
    status: str               # ok | empty | error
    observations: int = 0     # country-year datapoints captured
    countries: int = 0        # distinct countries with data
    path: str = ""
    reason: str = ""          # for empty/error


@dataclass
class CoverageReport:
    source: str
    catalog_total: int = 0
    attempted: int = 0
    captured_ok: int = 0
    captured_empty: int = 0    # in catalog, but no data for the 54 countries
    errors: int = 0
    total_observations: int = 0
    missing: list[str] = field(default_factory=list)        # catalog series never attempted
    error_series: list[dict] = field(default_factory=list)  # series that failed with reason
    started: float = 0.0
    finished: float = 0.0
    notes: dict = field(default_factory=dict)

    @property
    def coverage_pct(self) -> float:
        denom = self.catalog_total or 1
        return round(100.0 * (self.captured_ok + self.captured_empty) / denom, 2)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        d = asdict(self)
        d["coverage_pct"] = self.coverage_pct
        path.write_text(json.dumps(d, indent=2))
        log.info("coverage[%s]: %.2f%% (%d ok / %d empty / %d err of %d catalog); %d obs",
                 self.source, self.coverage_pct, self.captured_ok, self.captured_empty,
                 self.errors, self.catalog_total, self.total_observations)


class SourceAdapter:
    """Base class. Subclasses set `name`/`family` and implement the contract."""
    name: str = "abstract"
    family: str = "abstract"

    def __init__(self, out_root: Path, iso2: set[str], cfg=None):
        self.out_root = out_root
        self.iso2 = sorted(iso2)
        self.cfg = cfg
        self.dir = out_root / self.name
        self.raw = self.dir / "raw"
        self.raw.mkdir(parents=True, exist_ok=True)

    # --- the three-step contract ---
    def discover_catalog(self) -> list[dict]:
        raise NotImplementedError

    def fetch_all(self, catalog: list[dict], limit: int | None = None) -> list[SeriesResult]:
        raise NotImplementedError

    def reconcile(self, catalog: list[dict], results: list[SeriesResult],
                  limit: int | None = None) -> CoverageReport:
        rep = CoverageReport(source=self.name, catalog_total=len(catalog),
                             attempted=len(results))
        done_ids = {r.series_id for r in results}
        for r in results:
            if r.status == "ok":
                rep.captured_ok += 1
                rep.total_observations += r.observations
            elif r.status == "empty":
                rep.captured_empty += 1
            else:
                rep.errors += 1
                rep.error_series.append({"series": r.series_id, "reason": r.reason})
        # series in the catalog we never attempted (only meaningful on a full run)
        if limit is None:
            rep.missing = [c["id"] for c in catalog if c["id"] not in done_ids]
        else:
            rep.notes["validation_slice"] = f"attempted {len(results)} of {len(catalog)} catalog series (--limit {limit})"
        return rep

    # --- helpers ---
    def save_series(self, series_id: str, payload: bytes | str) -> Path:
        safe = series_id.replace("/", "_").replace(":", "_")
        p = self.raw / f"{safe}.json"
        if isinstance(payload, str):
            payload = payload.encode()
        p.write_bytes(payload)
        return p

    def run(self, limit: int | None = None) -> CoverageReport:
        t0 = time.time()
        log.info("[%s] discovering catalog...", self.name)
        catalog = self.discover_catalog()
        (self.dir / "catalog.json").write_text(json.dumps(catalog, indent=2)[:50_000_000])
        log.info("[%s] catalog = %d series; fetching%s...", self.name, len(catalog),
                 f" (slice of {limit})" if limit else " ALL")
        results = self.fetch_all(catalog, limit=limit)
        rep = self.reconcile(catalog, results, limit=limit)
        rep.started, rep.finished = t0, time.time()
        rep.write(self.dir / "coverage_report.json")
        return rep

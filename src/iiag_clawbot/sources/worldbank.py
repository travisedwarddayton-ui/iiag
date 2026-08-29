"""World Bank adapter — the flagship REST-catalog source.

Completeness model:
  catalog  = the World Bank's *entire* indicator catalog (api.worldbank.org/v2/
             indicator), paginated to the last page -> ~20k+ series. This is the
             contract: anything in here is something the source claims to have.
  fetch    = for each indicator, one paged request covering ALL 54 African
             countries at once, all years. Pagination is fully followed (the
             classic place data goes missing). Each indicator -> one JSON file.
  reconcile= captured-vs-catalog, with 'empty' (no African data) distinguished
             from 'error', so a real gap is never confused with a legit blank.
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import SeriesResult, SourceAdapter

log = logging.getLogger("iiag.sources.worldbank")

BASE = "https://api.worldbank.org/v2"
PER_PAGE = 1000


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=1, max=20))
def _get(client: httpx.Client, url: str, params: dict) -> list | dict:
    r = client.get(url, params=params)
    r.raise_for_status()
    return r.json()


class WorldBankAdapter(SourceAdapter):
    name = "world_bank"
    family = "rest_catalog"

    def __init__(self, out_root, iso2, cfg=None):
        super().__init__(out_root, iso2, cfg)
        self._client = httpx.Client(timeout=60.0,
                                    headers={"User-Agent": "iiag-clawbot/0.1"})
        self._iso3 = self._map_iso2_to_iso3()

    # --- country identity grounded in the source's own list ---
    def _map_iso2_to_iso3(self) -> list[str]:
        data = _get(self._client, f"{BASE}/country",
                    {"format": "json", "per_page": 400})
        rows = data[1] if isinstance(data, list) and len(data) > 1 else []
        m = {}
        for c in rows:
            iso2 = (c.get("iso2Code") or "").lower()
            iso3 = c.get("id")
            if iso2 and iso3:
                m[iso2] = iso3
        iso3 = [m[i] for i in self.iso2 if i in m]
        missing = [i for i in self.iso2 if i not in m]
        if missing:
            log.warning("no WB iso3 mapping for: %s", missing)
        log.info("[world_bank] mapped %d/%d African countries to WB iso3",
                 len(iso3), len(self.iso2))
        return iso3

    # --- step 1: full catalog ---
    def discover_catalog(self) -> list[dict]:
        first = _get(self._client, f"{BASE}/indicator",
                     {"format": "json", "per_page": PER_PAGE, "page": 1})
        meta = first[0]
        pages = int(meta.get("pages", 1))
        catalog: list[dict] = []

        def page(p):
            d = _get(self._client, f"{BASE}/indicator",
                     {"format": "json", "per_page": PER_PAGE, "page": p})
            return d[1] or []

        catalog.extend(first[1] or [])
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(page, p): p for p in range(2, pages + 1)}
            for f in as_completed(futs):
                catalog.extend(f.result())
        out = [{"id": c["id"], "name": c.get("name", ""),
                "source": (c.get("source") or {}).get("value", "")} for c in catalog]
        log.info("[world_bank] catalog discovered: %d indicators across %d pages",
                 len(out), pages)
        return out

    # --- step 2: pull everything for the 54 countries ---
    def _fetch_indicator(self, ind: dict) -> SeriesResult:
        code = ind["id"]
        dest = self.raw / f"{code.replace('/', '_')}.json"
        if dest.exists() and dest.stat().st_size > 0:  # idempotent
            try:
                cached = json.loads(dest.read_text())
                obs = len(cached.get("data", []))
                return SeriesResult(code, "ok" if obs else "empty", obs,
                                    cached.get("countries", 0), str(dest))
            except Exception:
                pass
        countries = ";".join(self._iso3)
        url = f"{BASE}/country/{countries}/indicator/{code}"
        page = 1
        rows: list[dict] = []
        try:
            while True:
                d = _get(self._client, url,
                         {"format": "json", "per_page": PER_PAGE, "page": page})
                if not isinstance(d, list) or len(d) < 2 or d[1] is None:
                    break
                rows.extend(d[1])
                meta = d[0]
                if page >= int(meta.get("pages", 1)):
                    break
                page += 1
            ctry = {r["countryiso3code"] for r in rows if r.get("value") is not None}
            obs = sum(1 for r in rows if r.get("value") is not None)
            payload = {"indicator": code, "name": ind.get("name", ""),
                       "countries": len(ctry), "observations": obs, "data": rows}
            dest.write_text(json.dumps(payload))
            return SeriesResult(code, "ok" if obs else "empty", obs, len(ctry), str(dest))
        except Exception as e:
            return SeriesResult(code, "error", reason=str(e)[:160])

    def fetch_all(self, catalog: list[dict], limit: int | None = None) -> list[SeriesResult]:
        work = catalog[:limit] if limit else catalog
        results: list[SeriesResult] = []
        workers = (self.cfg.concurrency if self.cfg else 8)
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(self._fetch_indicator, ind): ind for ind in work}
            for f in as_completed(futs):
                results.append(f.result())
                done += 1
                if done % 200 == 0:
                    log.info("[world_bank] fetched %d/%d", done, len(work))
        return results

"""WHO Global Health Observatory adapter — second REST-catalog source.

Proves the family pattern generalizes beyond the World Bank with a *different*
API shape (OData, ISO3 country dim, sex/age disaggregations preserved).

  catalog  = /api/Indicator (the GHO's full indicator list, nextLink-paginated)
  fetch    = /api/{code} per indicator -> keep every row for the 54 African
             countries, ALL disaggregations (Dim1/Dim2/Dim3) and years.
  reconcile= identical contract as every other adapter (base.SourceAdapter).
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import SeriesResult, SourceAdapter
from .countries import iso2_to_iso3

log = logging.getLogger("iiag.sources.who_gho")
BASE = "https://ghoapi.azureedge.net/api"


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=1, max=20))
def _get(client: httpx.Client, url: str) -> dict:
    r = client.get(url, headers={"Accept": "application/json"})
    r.raise_for_status()
    return r.json()


class WhoGhoAdapter(SourceAdapter):
    name = "who_gho"
    family = "rest_catalog"

    def __init__(self, out_root, iso2, cfg=None):
        super().__init__(out_root, iso2, cfg)
        self._client = httpx.Client(timeout=90.0,
                                    headers={"User-Agent": "iiag-clawbot/0.1"})
        cache = (cfg.out_dir / "sources" / "_iso3_map.json") if cfg else None
        self._iso3 = set(iso2_to_iso3(set(self.iso2), cache).values())
        log.info("[who_gho] %d African ISO3 in country filter", len(self._iso3))

    def _paged(self, url: str) -> list[dict]:
        rows: list[dict] = []
        while url:
            d = _get(self._client, url)
            rows.extend(d.get("value", []))
            url = d.get("@odata.nextLink")
        return rows

    # --- step 1: full catalog ---
    def discover_catalog(self) -> list[dict]:
        rows = self._paged(f"{BASE}/Indicator")
        seen, out = set(), []
        for r in rows:
            code = r.get("IndicatorCode")
            if code and code not in seen:
                seen.add(code)
                out.append({"id": code, "name": r.get("IndicatorName", "")})
        log.info("[who_gho] catalog discovered: %d indicators", len(out))
        return out

    # --- step 2: pull every indicator, keep all African rows + disaggregations ---
    def _fetch_indicator(self, ind: dict) -> SeriesResult:
        code = ind["id"]
        dest = self.raw / f"{code.replace('/', '_')}.json"
        if dest.exists() and dest.stat().st_size > 0:
            try:
                c = json.loads(dest.read_text())
                return SeriesResult(code, "ok" if c.get("observations") else "empty",
                                    c.get("observations", 0), c.get("countries", 0), str(dest))
            except Exception:
                pass
        try:
            rows = self._paged(f"{BASE}/{code}")
            afr = [r for r in rows
                   if r.get("SpatialDimType") == "COUNTRY" and r.get("SpatialDim") in self._iso3]
            obs = sum(1 for r in afr if r.get("NumericValue") is not None)
            ctry = {r["SpatialDim"] for r in afr if r.get("NumericValue") is not None}
            payload = {"indicator": code, "name": ind.get("name", ""),
                       "countries": len(ctry), "observations": obs,
                       "disaggregated_rows": len(afr), "data": afr}
            dest.write_text(json.dumps(payload))
            return SeriesResult(code, "ok" if obs else "empty", obs, len(ctry), str(dest))
        except Exception as e:
            return SeriesResult(code, "error", reason=str(e)[:160])

    def fetch_all(self, catalog, limit=None):
        work = catalog[:limit] if limit else catalog
        results, done = [], 0
        workers = self.cfg.concurrency if self.cfg else 8
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(self._fetch_indicator, ind): ind for ind in work}
            for f in as_completed(futs):
                results.append(f.result())
                done += 1
                if done % 100 == 0:
                    log.info("[who_gho] fetched %d/%d", done, len(work))
        return results

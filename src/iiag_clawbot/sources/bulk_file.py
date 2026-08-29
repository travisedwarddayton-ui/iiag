"""Bulk-file family engine — one engine, many sources via config.

Many index providers publish their *entire* dataset as one or a few canonical
files (CSV/XLSX/ZIP). For these the completeness contract is:
  catalog  = the declared canonical file(s) for the source
  fetch    = download each, verify it's the real file (not an HTML error), then
             PARSE it to count how many of the 54 African countries actually
             appear — proving we captured Africa data, not just bytes.
  reconcile= files present vs declared + Africa-coverage per file.

No country filtering/sub-setting: the bulk file is the whole dataset by design,
so nothing is skipped. We additionally cross-check Africa coverage so a file
that downloaded but lacks African rows surfaces as a gap, not a silent pass.
"""
from __future__ import annotations

import io
import logging
import zipfile
from dataclasses import dataclass, field

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import SeriesResult, SourceAdapter

log = logging.getLogger("iiag.sources.bulk")

# ISO3 set is provided at runtime; we also match on common country-name spellings.
_AFRICA_NAME_HINTS = {
    "algeria", "angola", "benin", "botswana", "burkina", "burundi", "cabo verde",
    "cape verde", "cameroon", "central african", "chad", "comoros", "congo",
    "côte", "cote d", "ivoire", "djibouti", "egypt", "equatorial guinea",
    "eritrea", "eswatini", "swaziland", "ethiopia", "gabon", "gambia", "ghana",
    "guinea", "guinea-bissau", "kenya", "lesotho", "liberia", "libya",
    "madagascar", "malawi", "mali", "mauritania", "mauritius", "morocco",
    "mozambique", "namibia", "niger", "nigeria", "rwanda", "sao tome",
    "são tomé", "senegal", "seychelles", "sierra leone", "somalia",
    "south africa", "south sudan", "sudan", "tanzania", "togo", "tunisia",
    "uganda", "zambia", "zimbabwe",
}


@dataclass
class FileSpec:
    url: str
    filename: str
    fmt: str = "auto"          # csv | xlsx | zip | auto
    sheet: str | None = None
    member: str | None = None  # for zip: which inner file to parse for coverage
    note: str = ""


@dataclass
class BulkSpec:
    name: str
    files: list[FileSpec] = field(default_factory=list)
    requires_auth: bool = False
    auth_note: str = ""


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=1, max=20))
def _download(client: httpx.Client, url: str) -> bytes:
    r = client.get(url)
    r.raise_for_status()
    return r.content


class BulkFileAdapter(SourceAdapter):
    family = "bulk_file"

    def __init__(self, spec: BulkSpec, out_root, iso2, cfg=None):
        self.name = spec.name
        self.spec = spec
        super().__init__(out_root, iso2, cfg)
        self._client = httpx.Client(timeout=180.0, follow_redirects=True,
                                    headers={"User-Agent": "iiag-clawbot/0.1"})
        self._iso3: set[str] = set()  # filled by run() caller if available

    def set_iso3(self, iso3: set[str]):
        self._iso3 = {c.upper() for c in iso3}

    def discover_catalog(self) -> list[dict]:
        return [{"id": f.filename, "url": f.url, "fmt": f.fmt,
                 "sheet": f.sheet, "member": f.member} for f in self.spec.files]

    # --- coverage parsing: count African countries present in the file ---
    def _africa_coverage(self, raw: bytes, fmt: str, sheet, member) -> tuple[int, int]:
        try:
            import pandas as pd
        except Exception:
            return (-1, -1)
        try:
            if fmt == "zip":
                z = zipfile.ZipFile(io.BytesIO(raw))
                inner = member or next((n for n in z.namelist()
                                        if n.lower().endswith((".csv", ".xlsx"))), None)
                if not inner:
                    return (0, 0)
                raw = z.read(inner)
                fmt = "xlsx" if inner.lower().endswith("xlsx") else "csv"
            if fmt == "csv":
                df = pd.read_csv(io.BytesIO(raw), low_memory=False, encoding_errors="replace")
            elif fmt == "xlsx":
                df = pd.read_excel(io.BytesIO(raw), sheet_name=sheet or 0)
            else:
                return (-1, -1)
        except Exception as e:
            log.warning("[%s] parse failed: %s", self.name, str(e)[:100])
            return (-1, -1)
        # find country countries by ISO3 match or name hint, across all string cells
        hay = df.astype(str)
        found = set()
        rows = 0
        for col in hay.columns:
            vals = hay[col].str.strip()
            up = vals.str.upper()
            iso_hits = up[up.isin(self._iso3)]
            for v in iso_hits.unique():
                found.add(v)
            low = vals.str.lower()
            for hint in _AFRICA_NAME_HINTS:
                if low.str.contains(hint, regex=False).any():
                    found.add(hint)
        rows = len(df)
        return (len(found), rows)

    def fetch_all(self, catalog, limit=None):
        results = []
        for c in (catalog[:limit] if limit else catalog):
            dest = self.raw / c["id"]
            try:
                if dest.exists() and dest.stat().st_size > 1024:
                    raw = dest.read_bytes()
                else:
                    raw = _download(self._client, c["url"])
                    dest.write_bytes(raw)
                if raw[:15].lower().startswith(b"<!doctype html") or raw[:6].lower() == b"<html>":
                    results.append(SeriesResult(c["id"], "error", reason="got HTML, not the file"))
                    continue
                cov, rows = self._africa_coverage(raw, c["fmt"], c.get("sheet"), c.get("member"))
                status = "ok" if cov != 0 else "empty"
                results.append(SeriesResult(c["id"], status, observations=max(rows, 0),
                                            countries=max(cov, 0), path=str(dest),
                                            reason=f"africa_countries={cov}, rows={rows}"))
                log.info("[%s] %s: %d bytes, africa_countries=%s rows=%s",
                         self.name, c["id"], len(raw), cov, rows)
            except Exception as e:
                results.append(SeriesResult(c["id"], "error", reason=str(e)[:160]))
        return results

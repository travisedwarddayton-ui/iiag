"""Optional: harvest the live JSON API behind api.iiag.online/svc/.

The SPA loads an entire year's dataset in one call (`/svc/data/?year1=YYYY`),
so a full sweep is just one request per data-year plus the reference endpoints
— not a measure×location cross-product. Captured for completeness alongside
the published CSV/XLSX bundle.
"""
from __future__ import annotations

import logging

from .config import Config, API
from .manifest import Manifest, sha256_file
from .session import BrowserSession

log = logging.getLogger("iiag.api")


def api_targets(cfg: Config) -> list[tuple[str, str]]:
    """Return (url, filename) pairs."""
    out = [
        (f"{API}/svc/publicviews", "publicviews.json"),
        (f"{API}/svc/most/", "most.json"),
        (f"{API}/svc/external", "external.json"),
    ]
    for y in cfg.data_years:
        out.append((f"{API}/svc/data/?year1={y}", f"data-{y}.json"))
    return out


def harvest_api(session: BrowserSession, cfg: Config, manifest: Manifest) -> list[dict]:
    results: list[dict] = []
    for url, fn in api_targets(cfg):
        dest = cfg.api_dir / fn
        if not cfg.force and manifest.is_done(url, dest):
            continue
        try:
            status, body = session.fetch_bytes(url)
            if status == 200 and body[:1] in (b"{", b"["):
                dest.write_bytes(body)
                manifest.update(url, status="ok", path=str(dest), size=len(body),
                                via="api", content_type="application/json",
                                sha256=sha256_file(dest))
                results.append({"url": url, "status": "ok", "size": len(body)})
                log.info("api ok %s (%d b)", fn, len(body))
            else:
                manifest.update(url, status="failed", http=status, via="api")
                results.append({"url": url, "status": "failed", "http": status})
                log.warning("api fail %s http=%s", fn, status)
        except Exception as e:
            manifest.update(url, status="failed", via="api", error=str(e)[:120])
            results.append({"url": url, "status": "failed", "error": str(e)[:120]})
    manifest.save()
    return results

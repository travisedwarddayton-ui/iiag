"""Fetch engine.

Strategy per target:
  * direct  -> httpx GET (fast, concurrent via a thread pool)
  * browser -> real navigation + download event (Cloudflare WAF)

Escalation: a `direct` target that returns 403 (Cloudflare interstitial) or
clearly-HTML body for a binary file is re-queued for the browser path.
Idempotent: targets already verified in the manifest are skipped.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

from .config import Config, USER_AGENT
from .manifest import Manifest, sha256_file
from .session import BrowserSession
from .targets import Target

log = logging.getLogger("iiag.fetch")

_CF_INTERSTITIAL = b"Just a moment"


def _looks_blocked(body_head: bytes) -> bool:
    head = body_head[:600]
    return _CF_INTERSTITIAL in head or head[:15].lower().startswith(b"<!doctype html")


def _direct_one(t: Target, cfg: Config, manifest: Manifest) -> dict:
    dest = t.dest(cfg.raw_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    try:
        with httpx.Client(follow_redirects=True, timeout=cfg.request_timeout,
                          headers=headers) as c:
            r = c.get(t.url)
        if r.status_code == 200 and not _looks_blocked(r.content):
            dest.write_bytes(r.content)
            return {"url": t.url, "status": "ok", "path": str(dest),
                    "size": len(r.content), "content_type": r.headers.get("content-type", ""),
                    "via": "direct"}
        # blocked or non-200 -> escalate
        return {"url": t.url, "status": "escalate", "http": r.status_code, "via": "direct"}
    except Exception as e:
        return {"url": t.url, "status": "escalate", "error": str(e)[:120], "via": "direct"}


def fetch_direct(targets: list[Target], cfg: Config, manifest: Manifest) -> list[dict]:
    todo = [t for t in targets if cfg.force or not manifest.is_done(t.url, t.dest(cfg.raw_dir))]
    results: list[dict] = []
    if not todo:
        return results
    log.info("direct: %d/%d need fetching", len(todo), len(targets))
    with ThreadPoolExecutor(max_workers=cfg.concurrency) as ex:
        futs = {ex.submit(_direct_one, t, cfg, manifest): t for t in todo}
        for fut in as_completed(futs):
            results.append(fut.result())
            if cfg.polite_delay:
                time.sleep(cfg.polite_delay)
    return results


def fetch_browser(targets: list[Target], cfg: Config, manifest: Manifest,
                  session: BrowserSession) -> list[dict]:
    """Serial browser downloads for WAF-gated / escalated targets."""
    results: list[dict] = []
    for t in targets:
        dest = t.dest(cfg.raw_dir)
        if not cfg.force and manifest.is_done(t.url, dest):
            continue
        ok = session.download(t.url, dest)
        if ok and dest.exists() and dest.stat().st_size > 0:
            results.append({"url": t.url, "status": "ok", "path": str(dest),
                            "size": dest.stat().st_size, "via": "browser"})
        else:
            results.append({"url": t.url, "status": "failed", "via": "browser"})
    return results


def commit(results: list[dict], manifest: Manifest) -> None:
    for r in results:
        if r.get("status") == "ok":
            p = Path(r["path"])
            manifest.update(r["url"], status="ok", path=r["path"], size=r["size"],
                            content_type=r.get("content_type", ""), via=r["via"],
                            sha256=sha256_file(p))
    manifest.save()

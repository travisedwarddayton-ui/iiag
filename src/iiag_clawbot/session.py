"""Browser session: clears Cloudflare and captures WAF-gated downloads.

Two distinct Cloudflare obstacles on this site, both handled here:
  1. Managed JS challenge on iiag.online pages and api.iiag.online  -> solved by
     navigating with a real Chromium and waiting for the interstitial to clear.
  2. WAF rule challenging .zip/.xlsm on assets.iiag.online -> the file only
     arrives as a browser `download` event after the challenge solves.

The live browser is intentionally NOT part of the LangGraph state (it is not
serializable); it lives here and is handed to nodes as a resource.
"""
from __future__ import annotations

import logging
from pathlib import Path

from playwright.sync_api import sync_playwright

from .config import Config, SITE, USER_AGENT

log = logging.getLogger("iiag.session")


class BrowserSession:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._pw = None
        self._browser = None
        self.ctx = None
        self._cleared: set[str] = set()

    # --- lifecycle ---
    def start(self) -> "BrowserSession":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=self.cfg.headless, args=["--no-sandbox"])
        self.ctx = self._browser.new_context(
            user_agent=USER_AGENT,
            accept_downloads=True,
            viewport={"width": 1366, "height": 900},
        )
        self.clear(SITE + "/downloads.html")
        return self

    def close(self) -> None:
        try:
            if self.ctx:
                self.ctx.close()
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            pass

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()

    # --- cloudflare clearance ---
    def clear(self, url: str) -> bool:
        """Navigate to `url` and wait for the managed challenge to resolve.

        Returns True once the page title is no longer the interstitial.
        Clearance is per-host; we remember which hosts are cleared.
        """
        host = url.split("/")[2]
        page = self.ctx.new_page()
        try:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception:
                pass  # download/navigation aborts are fine
            for _ in range(30):
                page.wait_for_timeout(1000)
                try:
                    if "Just a moment" not in page.title():
                        self._cleared.add(host)
                        return True
                except Exception:
                    self._cleared.add(host)
                    return True
            return host in self._cleared
        finally:
            page.close()

    # --- the active page for discovery ---
    def render(self, url: str):
        """Return a populated page (caller closes it)."""
        page = self.ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        for _ in range(30):
            page.wait_for_timeout(1000)
            try:
                if "Just a moment" not in page.title() and page.locator("a").count() > 5:
                    break
            except Exception:
                break
        page.wait_for_timeout(3000)
        return page

    # --- WAF-gated download via a real navigation + download event ---
    def download(self, url: str, dest: Path, timeout_ms: int = 90000) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        page = self.ctx.new_page()
        captured = {"path": None}

        def _on_download(d):
            try:
                d.save_as(str(dest))
                captured["path"] = dest
            except Exception as e:
                log.warning("save_as failed for %s: %s", url, e)

        page.on("download", _on_download)
        try:
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            except Exception:
                pass  # a download navigation legitimately aborts the goto
            # Give Cloudflare time to solve, then the download event to fire.
            for _ in range(int(timeout_ms / 1000)):
                page.wait_for_timeout(1000)
                if captured["path"] and dest.exists() and dest.stat().st_size > 0:
                    return True
            return bool(captured["path"] and dest.exists())
        finally:
            page.close()

    # --- JSON API fetch (after host clearance), using the browser's cookies ---
    def fetch_bytes(self, url: str) -> tuple[int, bytes]:
        host = url.split("/")[2]
        if host not in self._cleared:
            self.clear(url)
        r = self.ctx.request.get(url, timeout=self.cfg.request_timeout * 1000)
        return r.status, r.body()

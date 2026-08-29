"""Discovery: derive the complete work-list from the live portal.

Primary source is the *rendered* downloads.html (the static HTML lacks the
JS-injected "Data and analysis files" section). We parse every file link and
classify it, rather than hardcoding URLs — so new files/languages are picked
up automatically. A small static seed guarantees the headline data files even
if the DOM changes.
"""
from __future__ import annotations

import logging
import re

from .config import Config, ASSETS, SITE
from .session import BrowserSession
from .targets import Target

log = logging.getLogger("iiag.discovery")

FILE_RE = re.compile(r"\.(xlsx|xlsm|xls|csv|zip|pdf|json)$", re.I)


def _classify(url: str, text: str) -> tuple[str, str, str | None, str | None]:
    """Return (category, subdir, lang, country)."""
    fn = url.rsplit("/", 1)[-1].lower()
    low = url.lower()
    lang = None
    m = re.search(r"_(EN|FR|AR|PT)\.", url)
    if m:
        lang = m.group(1)
    country = None
    mc = re.search(r"(?:profile|scorecard)-([a-z]{2})(?:_[A-Z]{2})?\.pdf", fn)
    if mc:
        country = mc.group(1)

    if "scores" in fn and fn.endswith(".xlsx"):
        return "scores", "data", lang, None
    if "csv-files" in fn and fn.endswith(".zip"):
        return "dataset", "data", lang, None
    if "portal" in fn and fn.endswith(".xlsm"):
        return "portal", "data", lang, None
    if "metadata" in fn:
        return "metadata", "data", lang, None
    if "/profiles/" in low or "profile-" in fn:
        return "profile", "profiles", lang, country
    if "/scorecards/" in low or "scorecard-" in fn:
        return "scorecard", "scorecards", lang, country
    return "report", "reports", lang, None


# Headline data files — guaranteed even if the DOM shifts.
SEED = [
    f"{ASSETS}/2024/2024-IIAG-scores.xlsx",
    f"{ASSETS}/2024/2024-IIAG-csv-files.zip",
    f"{ASSETS}/2024/2024-iiag-portal.xlsm",
    f"{ASSETS}/2024/2024-iiag-metadata_EN.xlsx",
]


def discover_files(session: BrowserSession, cfg: Config) -> list[Target]:
    urls: dict[str, str] = {}  # url -> link text
    page = session.render(f"{SITE}/downloads.html")
    try:
        links = page.eval_on_selector_all(
            "a[href]", "els => els.map(e => [e.textContent.trim(), e.href])")
    finally:
        page.close()
    for text, href in links:
        if href and FILE_RE.search(href.split("?")[0]):
            urls.setdefault(href, text or "")
    for s in SEED:
        urls.setdefault(s, "")

    targets: list[Target] = []
    for url, text in sorted(urls.items()):
        cat, subdir, lang, country = _classify(url, text)
        targets.append(Target(url=url, category=cat, subdir=subdir,
                              lang=lang, country=country,
                              meta={"link_text": " ".join(text.split())[:80]}))
    log.info("discovered %d file targets", len(targets))
    return targets

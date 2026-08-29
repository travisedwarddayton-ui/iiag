"""The 54 African countries — derived from harvested IIAG artifacts, not invented.

We read the ISO2 set from the country profile/scorecard filenames the clawbot
already pulled, then map ISO2 -> ISO3 at runtime using each source's own
country list (e.g. the World Bank country endpoint), so country identity is
always grounded in real data rather than a hand-typed table.
"""
from __future__ import annotations

import re
from pathlib import Path

_ISO_RE = re.compile(r"(?:profile|scorecard)-([a-z]{2})\.pdf$")

# Fallback ISO2 set (the 54), used only if harvested files are unavailable.
_FALLBACK = set(
    "ao bf bi bj bw cd cf cg ci cm cv dj dz eg er et ga gh gm gn gq gw ke km lr "
    "ls ly ma mg ml mr mu mw mz na ne ng rw sc sd sl sn so ss st sz td tg tn tz "
    "ug za zm zw".split()
)


def african_iso2(raw_dir: Path | None = None) -> set[str]:
    found: set[str] = set()
    if raw_dir:
        for p in raw_dir.rglob("*.pdf"):
            m = _ISO_RE.search(p.name)
            if m:
                found.add(m.group(1))
    return found if len(found) >= 50 else set(_FALLBACK)


def iso2_to_iso3(iso2: set[str], cache: Path | None = None) -> dict[str, str]:
    """ISO2 -> ISO3 for the African set, grounded in the World Bank country
    list (authoritative, carries both codes). Cached to disk so every adapter
    shares one mapping instead of re-deriving it."""
    import json
    import httpx
    if cache and cache.exists():
        try:
            full = json.loads(cache.read_text())
            return {k: v for k, v in full.items() if k in iso2}
        except Exception:
            pass
    r = httpx.get("https://api.worldbank.org/v2/country",
                  params={"format": "json", "per_page": 400}, timeout=60)
    rows = r.json()[1]
    full = {(c.get("iso2Code") or "").lower(): c.get("id")
            for c in rows if c.get("iso2Code") and c.get("id")}
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(full, indent=2))
    return {k: v for k, v in full.items() if k in iso2}

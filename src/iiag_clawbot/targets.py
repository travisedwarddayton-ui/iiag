"""The unit of work: a single downloadable artifact."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .config import BROWSER_ONLY_EXT


@dataclass
class Target:
    url: str
    category: str            # scores | dataset | metadata | report | profile | scorecard | api
    subdir: str = ""         # relative subdir under raw/
    filename: str = ""       # override filename; else derived from url
    lang: str | None = None
    country: str | None = None
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.filename:
            self.filename = os.path.basename(self.url.split("?")[0]) or "index"

    @property
    def ext(self) -> str:
        return os.path.splitext(self.filename)[1].lower()

    @property
    def strategy(self) -> str:
        """How to fetch: direct HTTP, or a real browser (Cloudflare WAF)."""
        return "browser" if self.ext in BROWSER_ONLY_EXT else "direct"

    def dest(self, raw_dir: Path) -> Path:
        d = raw_dir / self.subdir if self.subdir else raw_dir
        return d / self.filename

    def key(self) -> str:
        return self.url

"""Central configuration. No magic constants scattered across the codebase."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Real Chrome UA — required to satisfy Cloudflare's managed challenge.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Hosts that make up the portal (discovered by mapping the SPA bundle).
SITE = "https://iiag.online"
ASSETS = "https://assets.iiag.online"
API = "https://api.iiag.online"

# Edition currently published on the portal, and the data years it covers.
EDITION = "2024"
DATA_YEARS = list(range(2014, 2024))  # 2014-2023 inclusive
LANGS = ["EN", "FR", "AR", "PT"]

# File extensions Cloudflare's WAF challenges on the assets host -> need browser.
BROWSER_ONLY_EXT = {".zip", ".xlsm"}


@dataclass
class Config:
    out_dir: Path = field(default_factory=lambda: Path(os.environ.get(
        "IIAG_OUT", "/mnt/projects/dev/iiag/data")))
    edition: str = EDITION
    langs: list[str] = field(default_factory=lambda: list(LANGS))
    data_years: list[int] = field(default_factory=lambda: list(DATA_YEARS))
    concurrency: int = 8
    headless: bool = True
    harvest_api: bool = True          # also sweep the /svc/ JSON API
    harvest_files: bool = True        # download published static files
    force: bool = False               # ignore manifest, re-download everything
    max_verify_retries: int = 2
    request_timeout: float = 60.0
    polite_delay: float = 0.0         # extra seconds between asset requests

    # --- derived paths ---
    @property
    def raw_dir(self) -> Path:
        return self.out_dir / "raw"

    @property
    def extracted_dir(self) -> Path:
        return self.out_dir / "extracted"

    @property
    def api_dir(self) -> Path:
        return self.out_dir / "api"

    @property
    def manifest_path(self) -> Path:
        return self.out_dir / "manifest.json"

    @property
    def log_path(self) -> Path:
        return self.out_dir / "clawbot.log"

    def ensure_dirs(self) -> None:
        for p in (self.out_dir, self.raw_dir, self.extracted_dir, self.api_dir):
            p.mkdir(parents=True, exist_ok=True)

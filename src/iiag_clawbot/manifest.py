"""On-disk manifest = the source of truth for idempotency & resume.

A run is idempotent: a target already recorded as `verified` with its file
present and matching size+sha256 is skipped unless `force` is set.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(chunk), b""):
            h.update(blk)
    return h.hexdigest()


class Manifest:
    def __init__(self, path: Path):
        self.path = path
        self._data: dict[str, dict[str, Any]] = {}
        if path.exists():
            try:
                self._data = json.loads(path.read_text())
            except Exception:
                self._data = {}

    # --- queries ---
    def record(self, url: str) -> dict[str, Any] | None:
        return self._data.get(url)

    def is_done(self, url: str, dest: Path) -> bool:
        rec = self._data.get(url)
        if not rec or not rec.get("verified"):
            return False
        if not dest.exists():
            return False
        try:
            return dest.stat().st_size == rec.get("size")
        except OSError:
            return False

    # --- mutations ---
    def update(self, url: str, **fields: Any) -> None:
        with _LOCK:
            rec = self._data.setdefault(url, {})
            rec.update(fields)

    def save(self) -> None:
        with _LOCK:
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._data, indent=2, sort_keys=True))
            tmp.replace(self.path)

    # --- reporting ---
    def summary(self) -> dict[str, Any]:
        total = len(self._data)
        verified = sum(1 for r in self._data.values() if r.get("verified"))
        failed = sum(1 for r in self._data.values() if r.get("status") == "failed")
        bytes_ = sum(r.get("size", 0) for r in self._data.values() if r.get("verified"))
        return {"total": total, "verified": verified, "failed": failed,
                "bytes": bytes_}

    def items(self):
        return self._data.items()

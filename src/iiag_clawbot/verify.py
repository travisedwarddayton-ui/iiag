"""Verify downloaded artifacts: right type, non-trivial, structurally sound.

Catches the classic failure mode where a Cloudflare HTML interstitial gets
saved under a .zip/.xlsx name. A target that fails verification is flagged so
the graph can re-queue it through the browser path.
"""
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

log = logging.getLogger("iiag.verify")

_MAGIC = {
    ".pdf": b"%PDF",
    ".zip": b"PK\x03\x04",
    ".xlsx": b"PK\x03\x04",   # OOXML is a zip
    ".xlsm": b"PK\x03\x04",
    ".xls": b"\xd0\xcf\x11\xe0",
}
_MIN_BYTES = 256


def verify_file(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return False, "missing"
    size = path.stat().st_size
    if size < _MIN_BYTES:
        return False, f"too small ({size}b)"
    ext = path.suffix.lower()
    with open(path, "rb") as fh:
        head = fh.read(8)
    if _CF_HTML(head):
        return False, "html interstitial, not a file"
    magic = _MAGIC.get(ext)
    if magic and not head.startswith(magic):
        return False, f"bad magic for {ext}: {head[:4]!r}"
    if ext in (".zip", ".xlsx", ".xlsm"):
        try:
            with zipfile.ZipFile(path) as z:
                bad = z.testzip()
                if bad is not None:
                    return False, f"corrupt zip entry: {bad}"
        except zipfile.BadZipFile:
            return False, "not a valid zip/ooxml"
    if ext == ".json":
        import json
        try:
            json.loads(path.read_text())
        except Exception as e:
            return False, f"bad json: {e}"[:80]
    return True, "ok"


def _CF_HTML(head: bytes) -> bool:
    return head[:9].lower() in (b"<!doctype", b"<!DOCTYPE".lower()) or head[:5].lower() == b"<html"


def verify_all(paths: list[Path]) -> dict[str, tuple[bool, str]]:
    out = {}
    for p in paths:
        ok, why = verify_file(p)
        out[str(p)] = (ok, why)
        if not ok:
            log.warning("verify FAIL %s: %s", p.name, why)
    return out

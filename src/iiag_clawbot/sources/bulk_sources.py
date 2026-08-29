"""Verified canonical-file specs for bulk-file sources.

Every URL here has been probed live (HTTP 200 + correct content-type) before
being committed. Adding a source = probe its real download, then declare it.
Unverified or auth-gated sources are NOT given fake URLs — they stay declared in
the registry as pending so the gap is explicit.
"""
from __future__ import annotations

from .bulk_file import BulkSpec, FileSpec

BULK_SPECS: dict[str, BulkSpec] = {
    # verified 2026-06-12: HTTP 200 xlsx, 457 KB
    "freedom_house": BulkSpec(
        name="freedom_house",
        files=[FileSpec(
            url="https://freedomhouse.org/sites/default/files/2024-02/All_data_FIW_2013-2024.xlsx",
            filename="All_data_FIW_2013-2024.xlsx", fmt="xlsx", sheet="FIW13-24",
            note="Freedom in the World aggregate + subscores, all years")],
    ),
    # verified 2026-06-12: HTTP 200 csv, 643 KB
    "pts": BulkSpec(
        name="pts",
        files=[FileSpec(
            url="https://www.politicalterrorscale.org/Data/Files/PTS-2024.csv",
            filename="PTS-2024.csv", fmt="csv",
            note="Political Terror Scale, country-year, all sources A/H/S")],
    ),
}

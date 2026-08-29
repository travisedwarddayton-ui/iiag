"""Registry mapping the ~49 IIAG sources to adapter factories and access families.

Each entry: source_key -> (display_name, family, factory|None)
A factory is callable(out_root, iso2, cfg) -> SourceAdapter. `None` means the
adapter is declared but not yet implemented — an explicit, visible gap, never a
silent omission. Bulk sources share one engine via per-source specs.
"""
from __future__ import annotations

from .bulk_file import BulkFileAdapter
from .bulk_sources import BULK_SPECS
from .who_gho import WhoGhoAdapter
from .worldbank import WorldBankAdapter

FAMILIES = {
    "rest_catalog": "enumerate list-all-indicators endpoint, pull every code",
    "sdmx": "enumerate dataflows, pull every series",
    "bulk_file": "one canonical file = the whole dataset",
    "keyed_api": "catalog behind registration/API key",
    "portal_api": "dataset listing endpoint",
    "derived": "IIAG's own computation; no upstream download",
}


def _bulk_factory(key):
    spec = BULK_SPECS[key]
    return lambda out_root, iso2, cfg: BulkFileAdapter(spec, out_root, iso2, cfg)


# source_key -> (display, family, factory_or_None)
SOURCES: dict[str, tuple] = {
    "world_bank": ("World Bank", "rest_catalog", WorldBankAdapter),
    "who_gho": ("World Health Organization (GHO)", "rest_catalog", WhoGhoAdapter),
    "freedom_house": ("Freedom House", "bulk_file", _bulk_factory("freedom_house")),
    "pts": ("Political Terror Scale", "bulk_file", _bulk_factory("pts")),
    # --- declared, adapters pending (verified-build in progress) ---
    "imf": ("International Monetary Fund", "sdmx", None),
    "ilo": ("International Labour Organization", "sdmx", None),
    "unesco_uis": ("UNESCO Institute for Statistics", "sdmx", None),
    "unicef": ("UNICEF", "sdmx", None),
    "fao": ("Food and Agriculture Organization", "bulk_file", None),
    "unctad": ("UN Conference on Trade and Development", "sdmx", None),
    "itu": ("International Telecommunication Union", "portal_api", None),
    "unaids": ("UNAIDS", "sdmx", None),
    "undesa": ("UN DESA", "sdmx", None),
    "un_igme": ("UN Inter-agency Group for Child Mortality", "sdmx", None),
    "unhcr": ("UN High Commissioner for Refugees", "portal_api", None),
    "vdem": ("Varieties of Democracy", "bulk_file", None),
    "wid": ("WID.world", "bulk_file", None),
    "wjp": ("World Justice Project", "bulk_file", None),
    "rsf": ("Reporters sans frontieres", "bulk_file", None),
    "bertelsmann": ("Bertelsmann Stiftung (BTI)", "bulk_file", None),
    "yale_epi": ("Yale/Columbia EPI", "bulk_file", None),
    "ffp": ("Fund for Peace (Fragile States Index)", "bulk_file", None),
    "ibp": ("International Budget Partnership", "bulk_file", None),
    "odw": ("Open Data Watch (ODIN)", "bulk_file", None),
    "idmc": ("Internal Displacement Monitoring Centre", "keyed_api", None),
    "acled": ("Armed Conflict Location & Event Data", "keyed_api", None),
    "afrobarometer": ("Afrobarometer", "keyed_api", None),
    "ucdp": ("Uppsala Conflict Data Program", "keyed_api", None),
    "oec": ("Observatory of Economic Complexity", "rest_catalog", None),
}


def get_factory(key: str):
    entry = SOURCES.get(key)
    if not entry or entry[2] is None:
        fam = entry[1] if entry else "?"
        raise KeyError(f"no adapter implemented for '{key}' (family {fam})")
    return entry[2]

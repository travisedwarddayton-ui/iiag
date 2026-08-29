# IIAG upstream-source harvest — build status

Mission: download ALL data from every source IIAG consolidates. No skipping, no
assumptions, LangGraph-orchestrated, every endpoint verified live.

## Completeness model
Catalog-as-contract: each adapter enumerates the source's own full catalog, pulls
everything for the 54 African countries, then reconciles captured-vs-catalog and
writes `coverage_report.json` (ok / empty / error / missing, with reasons).

## Family engines
| engine | status | proven on |
|---|---|---|
| rest_catalog | ✅ built | World Bank (29,511 indicators), WHO GHO (3,059) |
| bulk_file | ✅ built | Freedom House (54/54 countries), PTS |
| sdmx | 🔨 in progress | IMF/ILO/UNICEF endpoints verified live |
| keyed_api | ⬜ todo | ACLED/UCDP/IDMC now need tokens (verified) |
| portal_api | ⬜ todo | UNHCR API verified live |

## Sources implemented: 4 / ~49
world_bank ✅ · who_gho ✅ · freedom_house ✅ · pts ✅

## Verified-live endpoints (ready to wire)
- IMF: https://api.imf.org/external/sdmx/2.1/dataflow (SDMX-JSON) ✅
- ILO: https://sdmx.ilo.org/rest/dataflow/ILO/all/latest ✅
- UNESCO-UIS: https://api.uis.unesco.org/api/public/definitions/indicators ✅
- UNICEF: https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/dataflow/UNICEF/all/latest (SDMX-ML) ✅
- FAO: https://bulks-faostat.fao.org/production/datasets_E.json (bulk catalog) ✅
- UNHCR: https://api.unhcr.org/population/v1/population/ ✅

## Verified gated (need credentials — flagged, NOT skipped silently)
- UCDP: x-ucdp-access-token required
- ITU DataHub: AccessDenied
- IDMC Helix: 403
- ACLED: API key + email
- FAO services API: Authorization header (→ using bulk catalog instead)

## Endpoints still to resolve (probe ongoing)
UNCTAD, V-Dem (download URL moved), WID, WJP, RSF, BTI, Yale EPI, FSI, IBP, ODW,
Afrobarometer, OEC, UNAIDS, UNDESA, UN-IGME, UN-Habitat, UPU.

## Next
1. SDMX engine (IMF→ILO→UNICEF→UNAIDS→UNDESA) with DSD-driven country filtering.
2. Resolve + wire remaining bulk/portal/keyed sources (verify each URL).
3. LangGraph multi-source orchestrator + master coverage matrix + completeness critic.
4. Full run.

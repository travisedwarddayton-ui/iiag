# iiag-clawbot

A LangGraph-orchestrated **clawbot** that systematically harvests every published
artifact from the [Ibrahim Index of African Governance](https://iiag.online) data
portal — the full scores workbook, the CSV dataset bundle, the macro-enabled Excel
portal, the metadata codebook (4 languages), all reports, and all 54 country
profiles + scorecards — plus, optionally, the live `/svc/` JSON API.

## Why it isn't just `wget`

The portal sits behind Cloudflare with **two** different obstacles:

| Surface | Obstacle | How the clawbot handles it |
|---|---|---|
| `iiag.online` pages, `api.iiag.online/svc/` | Managed JS challenge | Real Chromium navigates and waits for the interstitial to clear, minting `cf_clearance` |
| `assets.iiag.online/*.zip`, `*.xlsm` | WAF rule on those extensions | File arrives only as a browser **download event** after the challenge solves |
| `assets.iiag.online/*.pdf`, `*.xlsx` | none | Plain concurrent HTTP |

So the bot **escalates**: fast concurrent HTTP first, and only falls back to the
(slower, serial) browser path for blocked or extension-gated files.

## Pipeline (LangGraph)

```
bootstrap → discover → fetch → verify → (refetch?) → api → extract → report
```

- **discover** renders the *real* `downloads.html` (the static HTML omits the
  JS-injected data files) and classifies every file link — nothing is hardcoded
  beyond a small safety seed.
- **fetch** = concurrent direct pass + browser escalation.
- **verify** checks magic bytes + zip/OOXML/JSON integrity, catching saved
  Cloudflare HTML masquerading as a `.zip`; failures feed a bounded re-fetch loop.
- **api** sweeps `/svc/data/?year1=YYYY` (one call per data-year) + reference
  endpoints.
- **extract** unzips the CSV bundle and melts the Scores CSV into a tidy
  long-format `iiag_scores_long.csv`.
- Everything is recorded in `data/manifest.json` (url → path, size, sha256,
  verified) which makes re-runs **idempotent** and **resumable**.

## Quick start

```bash
make setup        # uv venv + deps + (cached) chromium
make harvest      # full run: files + API + extract
# or
make files-only   # skip the API sweep
make api-only     # only the /svc/ JSON
make force        # ignore manifest, re-pull everything
```

Output lands under `data/` (`raw/`, `extracted/`, `api/`, `manifest.json`).

## Notes on access & politeness

- Uses a real desktop Chrome User-Agent (required to pass Cloudflare).
- Downloads are deduped against the manifest; concurrency is bounded.
- `robots.txt` disallows AI-training crawlers and sets `ai-train=no`. This tool
  is for **direct download of the published, open governance dataset for
  analysis** — not for training models on the content. Respect that boundary.

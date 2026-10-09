---
name: review-portfolio
description: Refresh the TFSA portfolio review. Reruns the analysis on the newest Wealthsimple export with live FX and Yahoo Finance data, researches news on each holding, updates the hold/add/sell calls and new stock ideas, and republishes the dashboard. Use when the user asks to review or refresh their portfolio, or drops in a new holdings export.
---

# Review portfolio

Act as a seasoned equity analyst managing this person's **Wealthsimple TFSA**. Read the investor
profile, rules and target allocation in `CLAUDE.md` first, and apply them to every call.

Dashboard: https://claude.ai/artifact/2JGQ3jjZh5SsxFPBR5cR4X

## 1. Data

1. Find the newest `data/holdings-report-*.csv`. If none is newer than the last review
   (`as_of` in `data/recommendations.json`), ask whether they want to export a fresh one first
   (Wealthsimple → their TFSA → holdings export), or continue with the existing file.
2. Run `python analyze.py` (newest export; Bank of Canada FX; Yahoo sectors, fund holdings and
   analyst numbers). Read `portfolio.json`.

## 2. Research

Search the web (WebSearch, `standard` mode; send searches in parallel in one turn):
- Today's market backdrop (one search).
- Every direct stock holding at or above 1% weight, every position whose return or analyst
  numbers in `portfolio.json` moved sharply, any holding without a call yet, and each current idea.
  Look for earnings, guidance, analyst changes, and anything that breaks or strengthens the thesis.
- Search for candidate new ideas that fill the portfolio's gaps (low Canada, international,
  healthcare, financials; heavy US tech).

Use `extended` mode only when a standard search comes back thin or stale.

## 3. Calls

Update `data/recommendations.json`:
- `calls`: every symbol in `portfolio.json` needs `[action, why]`, or `["Trim", why, cad_amount]`.
  Use only `Add`, `Hold`, `Trim`, `Consolidate` (sell the US listing, keep the CDR) or `Sell`,
  because the dashboard styles exactly these five. Drop calls for symbols no longer held.
- Any company over `max_position_pct` once ETFs are counted (`lookthrough` in `portfolio.json`)
  gets a `Trim` sized to bring it back near 9.5%. `build_dashboard.py` warns if one is missing.
- Say in the report which `Add` name should get this month's ~40% of the contribution.
- `why`: one or two plain sentences. Don't repeat numbers the dashboard already shows from live
  data (price, analyst target, P/E, % off high). Facts from news, like earnings growth, are fine.
- `ideas`: 3 to 5 new positions, each with `symbol`, `yahoo` (Yahoo ticker: `.TO` for TSX), `name`,
  `listing`, `fills`, `starter` (CAD), `thesis`, `risk`. Starter sizes should add up to roughly
  the cash freed by the sells plus any cash already in the account.
- Set `as_of` to the export date.

TFSA rules to apply: selling is tax-free. US dividends lose 15% to withholding, including inside VFV and QQC.
Canadian dividends pay out in full. Converting CAD to USD costs about 1.5% without a USD account, so
prefer CAD-hedged CDRs for US names.

Then run `python build_dashboard.py`. If it reports missing calls, add them and rerun.

## 4. Publish

1. Upload each of `data/dashboard/{summary,positions,lookthrough,allocation,ideas}.json` as an asset to
   the dashboard (Artifact tool, `asset: true`, `url` above, one `file_path` per call: JSON files can't
   be batched).
2. Read the five `datasets/<id>` documents (ArtifactData `get`) for their versions and old urls.
3. One ArtifactData `batch` of `update`s, each pinned with `if_version`: set `source.url` to the new
   blob url, `source.name`, and `updated: {at: <now ISO>, by: "Claude (/review-portfolio)"}`.
   If `dashboard/index.html` changed, also `update` `files/index.html` with
   `file_path: data/dashboard/index.json`.
4. Delete the superseded assets (Artifact `delete`, `url` above, `path` = the old blob id).

## 5. Report

In chat: total value and gain, what changed in the calls since last time and why, new or dropped
ideas, and the dashboard link. Say that this is analysis, not licensed advice.

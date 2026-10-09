"""Summarize a Wealthsimple holdings export into portfolio.json for the dashboard.

Usage: python analyze.py [data/holdings-report-YYYY-MM-DD.csv] [--fx USDCAD]

With no file, uses the newest holdings-report-*.csv in data/. FX comes from the Bank of Canada,
sectors, countries, fund holdings and analyst numbers from Yahoo Finance (see market.py).
"""
import argparse
import csv
import glob
import json
import os
from collections import defaultdict

import market

# Funds Yahoo has no holdings for are classified by what their name says they hold.
COMMODITY_WORDS = ("gold", "silver", "bullion", "bitcoin", "ether", "crypto")


def yahoo_symbol(row):
    """Yahoo ticker that best describes a row. CDRs use the US ticker; other TSX listings get .TO."""
    sym = row["Symbol"]
    if "CDR" in row["Name"]:
        return sym
    if row["Exchange"] == "TSX" and not sym.endswith(".TO"):
        return sym + ".TO"
    return sym


def display_symbol(sym):
    return sym.replace(".TO", "")


def classify(ysym):
    """Category and region for a holding."""
    m = market.meta(ysym)
    if m["type"] == "ETF":
        if market.fund_holdings(ysym):
            return "Index ETF", None
        name = (m["name"] or "").lower()
        if any(w in name for w in COMMODITY_WORDS):
            return "Commodities & crypto", "Commodities & crypto"
        return "Other fund", None
    sector = m["sector"] or "Other"
    if sector == "Technology" and "Semiconductor" in (m["industry"] or ""):
        sector = "Semiconductors"
    return sector, market.region_of_country(m["country"])


def load(path, fx):
    lots = defaultdict(lambda: {"value": 0.0, "book": 0.0, "listings": []})
    cash = 0.0
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not row.get("Symbol"):
                continue
            if row["Security Type"] == "CURRENCY":
                cash += float(row["Market Value"])
                continue
            ysym = yahoo_symbol(row)
            sym = display_symbol(ysym)
            mv = float(row["Market Value"])
            if row["Market Value Currency"] == "USD":
                mv *= fx
            lot = lots[sym]
            lot["yahoo"] = ysym
            lot["name"] = row["Name"].replace(" CDR (CAD Hedged)", "").strip()
            lot["value"] += mv
            lot["book"] += float(row["Book Value (CAD)"])
            lot["listings"].append({"listing": "CDR" if "CDR" in row["Name"] else row["Exchange"],
                                    "value": round(mv, 2)})
    return lots, cash


def latest_export():
    files = sorted(glob.glob(os.path.join("data", "holdings-report-*.csv")))
    if not files:
        raise SystemExit("No data/holdings-report-*.csv found. Export holdings from Wealthsimple first.")
    return files[-1]


def analyze(path, fx=None, with_market=True, top=12):
    """Full analysis of one export. fx=None uses the Bank of Canada rate; with_market=False skips
    the live analyst lookups (the slow part)."""
    fx, fx_date = (fx, "manual") if fx else market.usdcad()
    lots, cash = load(path, fx)
    total = sum(l["value"] for l in lots.values()) + cash
    book = sum(l["book"] for l in lots.values()) + cash

    positions = []
    region = defaultdict(float)
    lookthrough = defaultdict(float)
    for sym, l in sorted(lots.items(), key=lambda kv: -kv[1]["value"]):
        category, reg = classify(l["yahoo"])
        if category == "Index ETF":
            for r, w in market.region_mix(l["yahoo"]).items():
                region[r] += l["value"] * w
            for s, w in market.lookthrough(l["yahoo"]).items():
                lookthrough[display_symbol(s)] += l["value"] * w
            stats = {}
        else:
            region[reg or "Other"] += l["value"]
            lookthrough[sym] += l["value"]
            stats = market.metrics(l["yahoo"]) if with_market and category != "Commodities & crypto" else {}
        positions.append({
            "symbol": sym,
            "yahoo": l["yahoo"],
            "name": l["name"],
            "category": category,
            "listings": l["listings"],
            "value": round(l["value"], 2),
            "book": round(l["book"], 2),
            "gain": round(l["value"] - l["book"], 2),
            "gain_pct": round((l["value"] / l["book"] - 1) * 100, 1),
            "weight": round(l["value"] / total * 100, 2),
            "market": stats,
        })
    market.flush()

    by_cat = defaultdict(float)
    for p in positions:
        by_cat[p["category"]] += p["value"]

    exposure = [
        {"symbol": t, "direct": round(lots[t]["value"], 2) if t in lots else 0.0,
         "total": round(v, 2), "pct": round(v / total * 100, 2)}
        for t, v in sorted(lookthrough.items(), key=lambda kv: -kv[1])[:top]
    ]

    return {
        "as_of": os.path.basename(path).split("holdings-report-")[-1].replace(".csv", ""),
        "source_file": path,
        "usdcad": fx,
        "usdcad_date": fx_date,
        "total_value": round(total, 2),
        "total_book": round(book, 2),
        "total_gain": round(total - book, 2),
        "total_gain_pct": round((total / book - 1) * 100, 2),
        "cash": cash,
        "position_count": len(positions),
        "positions": positions,
        "categories": [{"category": c, "value": round(v, 2), "pct": round(v / total * 100, 1)}
                       for c, v in sorted(by_cat.items(), key=lambda kv: -kv[1])],
        "regions": {r: round(v / total * 100, 1) for r, v in sorted(region.items(), key=lambda kv: -kv[1])},
        "lookthrough": exposure,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--fx", type=float, help="override the Bank of Canada USD/CAD rate")
    args = ap.parse_args()
    path = args.csv or latest_export()
    out = analyze(path, args.fx)
    positions, exposure = out["positions"], out["lookthrough"]
    with open("portfolio.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print(f'{path}  USD/CAD {out["usdcad"]} ({out["usdcad_date"]})')
    print(f'Total ${out["total_value"]:,.2f}  gain {out["total_gain_pct"]:+.2f}%  regions {out["regions"]}')
    for p in positions:
        m = p["market"]
        extra = f'  target {m["upside_pct"]:+.0f}%' if m.get("upside_pct") is not None else ""
        print(f'{p["symbol"]:6} {p["weight"]:6.2f}%  ${p["value"]:>9.2f}  {p["gain_pct"]:+6.1f}%  {p["category"]}{extra}')
    print("\nLook-through:")
    for e in exposure:
        print(f'{e["symbol"]:6} {e["pct"]:5.2f}%  (direct ${e["direct"]:.0f})')


if __name__ == "__main__":
    main()

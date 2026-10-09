"""Turn portfolio.json + data/recommendations.json into the dashboard's datasets.

Run analyze.py first. Writes data/dashboard/{summary,positions,lookthrough,allocation,ideas}.json,
plus index.json (dashboard/index.html wrapped for upload).
"""
import json
import os
from collections import defaultdict

import market
from analyze import classify

OUT = os.path.join("data", "dashboard")
MARKET_FIELDS = ("upside_pct", "off_high_pct", "forward_pe", "rating", "analysts")


def write(name, rows):
    with open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)


def main():
    os.makedirs(OUT, exist_ok=True)
    pf = json.load(open("portfolio.json", encoding="utf-8"))
    rec = json.load(open(os.path.join("data", "recommendations.json"), encoding="utf-8"))
    total = pf["total_value"]

    missing = [p["symbol"] for p in pf["positions"] if p["symbol"] not in rec["calls"]]
    if missing:
        raise SystemExit(f"No call in data/recommendations.json for: {', '.join(missing)}")

    cap = rec.get("max_position_pct", 10)
    breaches = [e for e in pf["lookthrough"] if e["pct"] > cap]
    for e in breaches:
        if rec["calls"].get(e["symbol"], [""])[0] != "Trim":
            print(f'warning: {e["symbol"]} is {e["pct"]:.1f}% of the account (cap {cap}%) and has no Trim call')

    positions = []
    freed = defaultdict(float)  # category -> CAD freed by sells, trims and consolidations
    for p in pf["positions"]:
        action, why, *amount = rec["calls"][p["symbol"]]
        if action == "Sell":
            freed[p["category"]] += p["value"]
        elif action == "Trim":
            freed[p["category"]] += amount[0]
        elif action == "Consolidate":  # keep the CDR, sell the US-listed shares
            freed[p["category"]] += sum(l["value"] for l in p["listings"] if l["listing"] != "CDR")
        m = p["market"]
        positions.append({
            "symbol": p["symbol"], "name": p["name"], "category": p["category"],
            "listing": " + ".join(l["listing"] for l in p["listings"]),
            "value": p["value"], "book": p["book"], "gain": p["gain"], "gain_pct": p["gain_pct"],
            "weight": p["weight"], "action": action, "why": why,
            **{k: m.get(k) for k in MARKET_FIELDS},
        })

    ideas, added = [], defaultdict(float)
    for idea in rec["ideas"]:
        category, _ = classify(idea["yahoo"])
        added[category] += idea["starter"]
        m = market.metrics(idea["yahoo"])
        ideas.append({**idea, "category": category, "price": m.get("price"), "currency": m.get("currency"),
                      "target": m.get("target"), **{k: m.get(k) for k in MARKET_FIELDS}})
    market.flush()

    now = {c["category"]: c["value"] for c in pf["categories"]}
    allocation = [
        {"category": c,
         "now_pct": round(now.get(c, 0) / total * 100, 1),
         "after_pct": round((now.get(c, 0) - freed[c] + added[c]) / total * 100, 1)}
        for c in list(now) + [c for c in added if c not in now]
    ]

    sells = [p for p in positions if p["action"] in ("Sell", "Trim", "Consolidate")]
    regions = pf["regions"]
    summary = [{
        "as_of": pf["as_of"],
        "usdcad": pf["usdcad"],
        "usdcad_date": pf["usdcad_date"],
        "total_value": total,
        "total_book": pf["total_book"],
        "total_gain": pf["total_gain"],
        "total_gain_pct": pf["total_gain_pct"],
        "position_count": pf["position_count"],
        "under_1pct_count": sum(1 for p in positions if p["weight"] < 1),
        "us_pct": regions.get("US", 0),
        "canada_pct": regions.get("Canada", 0),
        "intl_pct": regions.get("International", 0),
        "sell_count": len(sells),
        "cash_freed": round(sum(freed.values()), 2),
        "top_lookthrough_symbol": pf["lookthrough"][0]["symbol"],
        "top_lookthrough_pct": pf["lookthrough"][0]["pct"],
        "max_position_pct": cap,
        "cap_breaches": len(breaches),
    }]

    write("summary", summary)
    write("positions", positions)
    write("lookthrough", pf["lookthrough"][:10])
    write("allocation", allocation)
    write("ideas", ideas)
    # The page itself, wrapped as the dashboard store's files/index.html document.
    with open(os.path.join("dashboard", "index.html"), encoding="utf-8") as f:
        write("index", {"text": f.read()})
    print(json.dumps(summary[0], indent=1))
    for a in allocation:
        print(a)
    for i in ideas:
        print(i["symbol"], i["category"], i["price"], i["currency"], "target", i["upside_pct"], "off high", i["off_high_pct"], "PE", i["forward_pe"])


if __name__ == "__main__":
    main()

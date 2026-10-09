"""Read-only MCP server over Wealthsimple CSV exports in data/.

No credentials and no account access: it only reads exported files, plus free public market data
(Bank of Canada FX, Yahoo Finance via market.py). Runs over stdio:

    python mcp_server.py
"""
import contextlib
import glob
import json
import os
import sys
from functools import wraps
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError  # message is shown to the model
from mcp.types import ToolAnnotations

# Clients like Claude Desktop launch servers from another directory; the scripts expect the repo root.
os.chdir(Path(__file__).resolve().parent)

import market  # noqa: E402
from analyze import analyze  # noqa: E402

mcp = MCPServer(
    "wealthsimple-portfolio",
    instructions=(
        "Read-only view of the user's Wealthsimple TFSA, built from CSV exports in data/. "
        "Values are in CAD. Data is only as fresh as the newest export: say its date when you answer. "
        "The investor profile and rules (10% look-through cap per company) are in CLAUDE.md."
    ),
)

_cache = {}
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False)


def _stdout_safe(fn):
    """stdout carries the MCP protocol, so anything a library prints goes to stderr instead."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        with contextlib.redirect_stdout(sys.stderr):
            return fn(*args, **kwargs)
    return wrapper


def _exports():
    files = sorted(glob.glob(os.path.join("data", "holdings-report-*.csv")))
    return {Path(f).stem.replace("holdings-report-", ""): f for f in files}


def _resolve(date):
    exports = _exports()
    if not exports:
        raise ToolError("No exports found. Drop a Wealthsimple holdings-report-YYYY-MM-DD.csv into data/.")
    if date is None:
        return list(exports.values())[-1]
    if date not in exports:
        raise ToolError(f"No export dated {date}. Available: {', '.join(exports)}")
    return exports[date]


def _analysis(date=None, with_market=False):
    path = _resolve(date)
    key = (path, os.path.getmtime(path), with_market)
    if key not in _cache:
        _cache[key] = analyze(path, with_market=with_market, top=25)
        market.flush()
    return _cache[key]


def _recommendations():
    try:
        with open(os.path.join("data", "recommendations.json"), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def list_exports() -> list[dict]:
    """List the holdings exports available, oldest first."""
    return [{"date": d, "file": f} for d, f in _exports().items()]


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def get_holdings(date: str | None = None, include_analyst_data: bool = False) -> dict:
    """Positions with value, cost, return and weight in CAD. US and CDR listings of one company are merged.

    Args:
        date: export date (YYYY-MM-DD); defaults to the newest export.
        include_analyst_data: add live Yahoo Finance analyst target, P/E and distance from the
            52-week high per stock. Slower (one lookup per stock).
    """
    a = _analysis(date, include_analyst_data)
    keep = ("symbol", "name", "category", "value", "book", "gain", "gain_pct", "weight", "listings")
    rows = [{k: p[k] for k in keep} | ({"market": p["market"]} if include_analyst_data else {})
            for p in a["positions"]]
    return {
        "as_of": a["as_of"], "usdcad": a["usdcad"], "total_value": a["total_value"],
        "total_book": a["total_book"], "total_gain": a["total_gain"], "total_gain_pct": a["total_gain_pct"],
        "cash": a["cash"], "positions": rows,
    }


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def get_allocation(by: Literal["category", "region"] = "category", date: str | None = None) -> dict:
    """Share of the account by sector category, or by region (US / Canada / International), with
    index ETFs split by what they hold."""
    a = _analysis(date)
    if by == "region":
        return {"as_of": a["as_of"], "by": "region", "percent": a["regions"]}
    return {"as_of": a["as_of"], "by": "category", "categories": a["categories"]}


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def get_concentration(cap_pct: float | None = None, date: str | None = None) -> dict:
    """Biggest company exposures counting ETF holdings (look-through), and any over the position cap.

    Args:
        cap_pct: limit per company in % of the account; defaults to the investor's rule (10%).
        date: export date; defaults to the newest.
    """
    a = _analysis(date)
    cap = cap_pct if cap_pct is not None else _recommendations().get("max_position_pct", 10)
    return {
        "as_of": a["as_of"],
        "cap_pct": cap,
        "note": "Only each fund's top holdings are counted, so smaller names inside funds are understated.",
        "exposures": a["lookthrough"],
        "over_cap": [e for e in a["lookthrough"] if e["pct"] > cap],
    }


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def compare_exports(from_date: str | None = None, to_date: str | None = None) -> dict:
    """What changed between two exports (defaults to the two newest). Splits each change into
    money added or removed (change in cost basis) and market movement."""
    dates = list(_exports())
    if len(dates) < 2 and not (from_date and to_date):
        raise ToolError("Need at least two exports to compare. Only found: " + ", ".join(dates or ["none"]))
    from_date = from_date or dates[-2]
    to_date = to_date or dates[-1]
    old, new = _analysis(from_date), _analysis(to_date)
    before = {p["symbol"]: p for p in old["positions"]}
    after = {p["symbol"]: p for p in new["positions"]}
    changes = []
    for sym in sorted(set(before) | set(after)):
        b, n = before.get(sym), after.get(sym)
        value = (n["value"] if n else 0) - (b["value"] if b else 0)
        flow = (n["book"] if n else 0) - (b["book"] if b else 0)
        changes.append({
            "symbol": sym,
            "status": "new" if not b else "closed" if not n else "held",
            "value_change": round(value, 2),
            "money_in_out": round(flow, 2),
            "market_move": round(value - flow, 2) if b and n else None,
            "weight_before": b["weight"] if b else 0,
            "weight_after": n["weight"] if n else 0,
        })
    changes.sort(key=lambda c: -abs(c["value_change"]))
    return {
        "from": from_date, "to": to_date,
        "total_value_change": round(new["total_value"] - old["total_value"], 2),
        "money_in_out": round(new["total_book"] - old["total_book"], 2),
        "market_move": round((new["total_value"] - old["total_value"]) - (new["total_book"] - old["total_book"]), 2),
        "positions": changes,
    }


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def get_recommendations() -> dict:
    """The current hold/add/trim/sell calls and new stock ideas from the last portfolio review."""
    r = _recommendations()
    if not r:
        return {"error": "No data/recommendations.json yet. Run /review-portfolio in Claude Code."}
    calls = [{"symbol": s, "action": c[0], "why": c[1], **({"amount_cad": c[2]} if len(c) > 2 else {})}
             for s, c in r["calls"].items()]
    return {"as_of": r.get("as_of"), "max_position_pct": r.get("max_position_pct"),
            "calls": calls, "ideas": r.get("ideas", [])}


@mcp.tool(annotations=READ_ONLY)
@_stdout_safe
def get_quote(symbol: str) -> dict:
    """Live price and analyst numbers for any stock from Yahoo Finance (use .TO for TSX, e.g. CSU.TO)."""
    m = market.meta(symbol)
    q = market.metrics(symbol)
    market.flush()
    if not q.get("price"):
        return {"error": f"Yahoo Finance has no quote for {symbol}. TSX tickers need .TO (e.g. SHOP.TO)."}
    return {"symbol": symbol, "name": m["name"], "sector": m["sector"], "industry": m["industry"],
            "country": m["country"], **q}


if __name__ == "__main__":
    mcp.run()

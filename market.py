"""Free market data: Bank of Canada FX and Yahoo Finance (via yfinance), cached under data/cache/.

Slow-changing facts (sector, country, fund holdings) are cached; prices and analyst numbers are
fetched fresh on every run.
"""
import json
import logging
import os
import sys
import time
import urllib.request

import yfinance as yf

# Some foreign holdings inside XEC/XEF aren't on Yahoo; those lookups fail quietly and count as International.
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

CACHE_DIR = os.path.join("data", "cache")
META_TTL = 30 * 86400
FUND_TTL = 7 * 86400
BOC_URL = "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?recent=1"

# Alphabet's two share classes are one company.
ALIASES = {"GOOG": "GOOGL"}


def _path(name):
    return os.path.join(CACHE_DIR, f"{name}.json")


def _load(name):
    try:
        with open(_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(name, obj):
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(_path(name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


_cache = {"meta": _load("meta"), "funds": _load("funds")}


def flush():
    _save("meta", _cache["meta"])
    _save("funds", _cache["funds"])


def usdcad():
    """Bank of Canada daily USD/CAD rate as (rate, date). Falls back to the last cached rate."""
    try:
        with urllib.request.urlopen(BOC_URL, timeout=15) as r:
            obs = json.load(r)["observations"][-1]
        result = {"rate": float(obs["FXUSDCAD"]["v"]), "date": obs["d"]}
        _save("fx", result)
    except Exception as e:  # network down: reuse the last known rate
        result = _load("fx")
        if not result:
            raise RuntimeError("Can't reach the Bank of Canada and no cached FX rate exists") from e
        # stderr, so warnings never mix into output that callers parse from stdout
        print(f"warning: using cached USD/CAD from {result['date']} ({e})", file=sys.stderr)
    return result["rate"], result["date"]


def meta(sym):
    """Sector, industry, country, type and name for a Yahoo symbol."""
    hit = _cache["meta"].get(sym)
    if hit and time.time() - hit["at"] < META_TTL:
        return hit
    try:
        info = yf.Ticker(sym).info or {}
    except Exception:
        info = {}
    hit = {
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "country": info.get("country"),
        "type": info.get("quoteType"),
        "name": info.get("longName") or info.get("shortName"),
        "at": time.time(),
    }
    _cache["meta"][sym] = hit
    return hit


def fund_holdings(sym):
    """Top holdings of a fund as {symbol: weight 0-1}. Empty for stocks and for funds Yahoo has no data on."""
    hit = _cache["funds"].get(sym)
    if hit and time.time() - hit["at"] < FUND_TTL:
        return hit["holdings"]
    holdings = {}
    try:
        top = yf.Ticker(sym).funds_data.top_holdings
        for h, w in top["Holding Percent"].items():
            h = ALIASES.get(h, h)
            holdings[h] = holdings.get(h, 0) + float(w)
    except Exception:
        pass
    _cache["funds"][sym] = {"holdings": holdings, "at": time.time()}
    return holdings


def metrics(sym):
    """Live price and analyst numbers for a stock."""
    try:
        info = yf.Ticker(sym).info or {}
    except Exception:
        return {}
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    target = info.get("targetMeanPrice")
    high = info.get("fiftyTwoWeekHigh")
    pe = info.get("forwardPE")
    return {
        "price": price,
        "currency": info.get("currency"),
        "target": target,
        "upside_pct": round((target / price - 1) * 100, 1) if price and target else None,
        "off_high_pct": round((price / high - 1) * 100, 1) if price and high else None,
        "forward_pe": round(pe, 1) if pe else None,
        "rating": (info.get("recommendationKey") or "").replace("_", " ") or None,
        "analysts": info.get("numberOfAnalystOpinions"),
    }


def region_of_country(country):
    if country == "United States":
        return "US"
    if country == "Canada":
        return "Canada"
    return "International"


def region_mix(fund, depth=0):
    """Regional split of a fund, from the countries of its top holdings (recursing into funds of funds)."""
    mix = {}
    holdings = fund_holdings(fund)
    for h, w in holdings.items():
        sub = fund_holdings(h) if depth < 3 else {}
        if sub:
            for r, rw in region_mix(h, depth + 1).items():
                mix[r] = mix.get(r, 0) + w * rw
        else:
            r = region_of_country(meta(h)["country"])
            mix[r] = mix.get(r, 0) + w
    total = sum(mix.values())
    return {r: v / total for r, v in mix.items()} if total else {}


def lookthrough(fund, depth=0):
    """Stock-level weights inside a fund (top holdings only, recursing into funds of funds)."""
    out = {}
    for h, w in fund_holdings(fund).items():
        sub = fund_holdings(h) if depth < 3 else {}
        if sub:
            for s, sw in lookthrough(h, depth + 1).items():
                out[s] = out.get(s, 0) + w * sw
        else:
            out[h] = out.get(h, 0) + w
    return out

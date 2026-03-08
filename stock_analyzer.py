"""Core stock analysis logic: data fetching, scoring, and recommendations."""

import sqlite3
import os
import logging

import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "watchlist.db")


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------


def get_db():
    """Return a connection to the SQLite watchlist database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables if they don't already exist."""
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS watchlist (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol    TEXT    NOT NULL UNIQUE,
            added_at  TEXT    DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol      TEXT    NOT NULL,
            alert_type  TEXT    NOT NULL CHECK(alert_type IN ('above', 'below')),
            price       REAL    NOT NULL,
            triggered   INTEGER DEFAULT 0,
            created_at  TEXT    DEFAULT (datetime('now'))
        );
        """
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Data fetching helpers
# ---------------------------------------------------------------------------


def _safe_float(value):
    """Return a Python float or None for non-finite / missing values."""
    try:
        v = float(value)
        if np.isfinite(v):
            return v
    except (TypeError, ValueError):
        pass
    return None


def fetch_stock_info(symbol: str) -> dict:
    """Return fundamental/snapshot data for *symbol*."""
    ticker = yf.Ticker(symbol)
    info = ticker.info or {}

    current_price = _safe_float(
        info.get("currentPrice") or info.get("regularMarketPrice")
    )

    return {
        "symbol": symbol.upper(),
        "name": info.get("longName") or info.get("shortName") or symbol.upper(),
        "sector": info.get("sector", "N/A"),
        "industry": info.get("industry", "N/A"),
        "current_price": current_price,
        "market_cap": _safe_float(info.get("marketCap")),
        "pe_ratio": _safe_float(info.get("trailingPE")),
        "forward_pe": _safe_float(info.get("forwardPE")),
        "pb_ratio": _safe_float(info.get("priceToBook")),
        "peg_ratio": _safe_float(info.get("pegRatio")),
        "dividend_yield": _safe_float(info.get("dividendYield")),
        "beta": _safe_float(info.get("beta")),
        "52w_high": _safe_float(info.get("fiftyTwoWeekHigh")),
        "52w_low": _safe_float(info.get("fiftyTwoWeekLow")),
        "avg_volume": _safe_float(info.get("averageVolume")),
        "revenue_growth": _safe_float(info.get("revenueGrowth")),
        "earnings_growth": _safe_float(info.get("earningsGrowth")),
        "profit_margin": _safe_float(info.get("profitMargins")),
        "debt_to_equity": _safe_float(info.get("debtToEquity")),
        "return_on_equity": _safe_float(info.get("returnOnEquity")),
        "free_cash_flow": _safe_float(info.get("freeCashflow")),
        "analyst_target": _safe_float(info.get("targetMeanPrice")),
        "recommendation": info.get("recommendationKey", "N/A"),
        "description": info.get("longBusinessSummary", ""),
    }


def fetch_price_history(symbol: str, period: str = "6mo") -> list[dict]:
    """Return OHLCV history as a list of dicts suitable for JSON."""
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period=period)
    if hist.empty:
        return []
    hist = hist.reset_index()
    records = []
    for _, row in hist.iterrows():
        records.append(
            {
                "date": str(row["Date"])[:10],
                "open": _safe_float(row["Open"]),
                "high": _safe_float(row["High"]),
                "low": _safe_float(row["Low"]),
                "close": _safe_float(row["Close"]),
                "volume": _safe_float(row["Volume"]),
            }
        )
    return records


# ---------------------------------------------------------------------------
# Technical indicators
# ---------------------------------------------------------------------------


def _compute_rsi(closes: pd.Series, period: int = 14) -> float | None:
    """Compute RSI for the last data point."""
    if len(closes) < period + 1:
        return None
    delta = closes.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    val = rsi.iloc[-1]
    return _safe_float(val)


def _compute_macd(closes: pd.Series):
    """Return (macd_line, signal_line, histogram) for the last data point."""
    if len(closes) < 26:
        return None, None, None
    ema12 = closes.ewm(span=12, adjust=False).mean()
    ema26 = closes.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    hist = macd - signal
    return _safe_float(macd.iloc[-1]), _safe_float(signal.iloc[-1]), _safe_float(hist.iloc[-1])


def compute_technicals(symbol: str) -> dict:
    """Return RSI, MACD, and moving-average data for *symbol*."""
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period="1y")
    if hist.empty:
        return {}
    closes = hist["Close"]

    sma20 = _safe_float(closes.rolling(20).mean().iloc[-1])
    sma50 = _safe_float(closes.rolling(50).mean().iloc[-1])
    sma200 = _safe_float(closes.rolling(200).mean().iloc[-1])
    rsi = _compute_rsi(closes)
    macd, signal, macd_hist = _compute_macd(closes)

    current = _safe_float(closes.iloc[-1])

    return {
        "rsi": rsi,
        "macd": macd,
        "macd_signal": signal,
        "macd_histogram": macd_hist,
        "sma_20": sma20,
        "sma_50": sma50,
        "sma_200": sma200,
        "current_price": current,
    }


# ---------------------------------------------------------------------------
# Buy / Sell recommendation engine
# ---------------------------------------------------------------------------


def generate_recommendation(info: dict, technicals: dict) -> dict:
    """
    Return a structured buy/sell/hold recommendation with supporting signals.
    Scoring:  +1 bullish signal, -1 bearish signal, 0 neutral.
    """
    signals = []
    score = 0

    rsi = technicals.get("rsi")
    if rsi is not None:
        if rsi < 30:
            signals.append({"label": "RSI oversold", "value": f"{rsi:.1f}", "bullish": True})
            score += 1
        elif rsi > 70:
            signals.append({"label": "RSI overbought", "value": f"{rsi:.1f}", "bullish": False})
            score -= 1
        else:
            signals.append({"label": "RSI neutral", "value": f"{rsi:.1f}", "bullish": None})

    macd = technicals.get("macd")
    signal_line = technicals.get("macd_signal")
    if macd is not None and signal_line is not None:
        if macd > signal_line:
            signals.append({"label": "MACD bullish crossover", "value": f"{macd:.2f}", "bullish": True})
            score += 1
        else:
            signals.append({"label": "MACD bearish crossover", "value": f"{macd:.2f}", "bullish": False})
            score -= 1

    price = technicals.get("current_price") or info.get("current_price")
    sma50 = technicals.get("sma_50")
    sma200 = technicals.get("sma_200")
    if price and sma50:
        if price > sma50:
            signals.append({"label": "Above 50-day MA", "value": f"${price:.2f} > ${sma50:.2f}", "bullish": True})
            score += 1
        else:
            signals.append({"label": "Below 50-day MA", "value": f"${price:.2f} < ${sma50:.2f}", "bullish": False})
            score -= 1
    if price and sma200:
        if price > sma200:
            signals.append({"label": "Above 200-day MA", "value": f"${price:.2f} > ${sma200:.2f}", "bullish": True})
            score += 1
        else:
            signals.append({"label": "Below 200-day MA", "value": f"${price:.2f} < ${sma200:.2f}", "bullish": False})
            score -= 1

    analyst = info.get("analyst_target")
    if analyst and price:
        upside = (analyst - price) / price * 100
        if upside > 10:
            signals.append({"label": "Analyst upside", "value": f"{upside:.1f}%", "bullish": True})
            score += 1
        elif upside < -10:
            signals.append({"label": "Analyst downside", "value": f"{upside:.1f}%", "bullish": False})
            score -= 1

    pe = info.get("pe_ratio")
    if pe and pe > 0:
        if pe < 20:
            signals.append({"label": "Low P/E", "value": f"{pe:.1f}x", "bullish": True})
            score += 1
        elif pe > 50:
            signals.append({"label": "High P/E", "value": f"{pe:.1f}x", "bullish": False})
            score -= 1

    if score >= 3:
        action = "STRONG BUY"
        color = "green"
    elif score >= 1:
        action = "BUY"
        color = "lightgreen"
    elif score <= -3:
        action = "STRONG SELL"
        color = "red"
    elif score <= -1:
        action = "SELL"
        color = "salmon"
    else:
        action = "HOLD"
        color = "goldenrod"

    return {"action": action, "score": score, "color": color, "signals": signals}


# ---------------------------------------------------------------------------
# Undervalued stock detection
# ---------------------------------------------------------------------------

# Rough sector-average P/E benchmarks (used as fallback)
_SECTOR_AVG_PE = {
    "Technology": 35,
    "Healthcare": 22,
    "Financials": 14,
    "Consumer Cyclical": 25,
    "Consumer Defensive": 20,
    "Energy": 12,
    "Industrials": 20,
    "Basic Materials": 15,
    "Utilities": 18,
    "Real Estate": 30,
    "Communication Services": 28,
}


def undervalued_score(info: dict) -> dict:
    """
    Return a 0-100 undervalued score and supporting reasons.
    Higher score = more undervalued / more attractive.
    """
    score = 50  # baseline
    reasons = []

    pe = info.get("pe_ratio")
    sector = info.get("sector", "")
    sector_pe = _SECTOR_AVG_PE.get(sector, 25)
    if pe and pe > 0:
        if pe < sector_pe * 0.7:
            score += 15
            reasons.append(f"P/E {pe:.1f}x is well below sector avg {sector_pe}x")
        elif pe < sector_pe:
            score += 7
            reasons.append(f"P/E {pe:.1f}x is below sector avg {sector_pe}x")
        else:
            score -= 5
            reasons.append(f"P/E {pe:.1f}x is above sector avg {sector_pe}x")

    peg = info.get("peg_ratio")
    if peg and peg > 0:
        if peg < 1:
            score += 15
            reasons.append(f"PEG {peg:.2f} < 1 – potentially undervalued vs growth")
        elif peg < 1.5:
            score += 5
            reasons.append(f"PEG {peg:.2f} – fairly valued")
        else:
            score -= 5
            reasons.append(f"PEG {peg:.2f} – may be overvalued vs growth")

    pb = info.get("pb_ratio")
    if pb and pb > 0:
        if pb < 1:
            score += 15
            reasons.append(f"P/B {pb:.2f} < 1 – trading below book value")
        elif pb < 3:
            score += 5
            reasons.append(f"P/B {pb:.2f} – reasonable")
        else:
            score -= 5
            reasons.append(f"P/B {pb:.2f} – premium to book value")

    high = info.get("52w_high")
    low = info.get("52w_low")
    price = info.get("current_price")
    if high and low and price:
        pct_from_high = (high - price) / high * 100
        if pct_from_high > 30:
            score += 10
            reasons.append(f"{pct_from_high:.0f}% below 52-week high")
        elif pct_from_high > 15:
            score += 5
            reasons.append(f"{pct_from_high:.0f}% below 52-week high")

    roe = info.get("return_on_equity")
    if roe and roe > 0.15:
        score += 5
        reasons.append(f"Strong ROE {roe*100:.1f}%")

    de = info.get("debt_to_equity")
    if de is not None:
        if de < 30:
            score += 5
            reasons.append(f"Low debt-to-equity {de:.1f}")
        elif de > 150:
            score -= 10
            reasons.append(f"High debt-to-equity {de:.1f}")

    score = max(0, min(100, score))

    if score >= 70:
        verdict = "Likely Undervalued"
        verdict_color = "green"
    elif score >= 55:
        verdict = "Fairly Valued"
        verdict_color = "goldenrod"
    else:
        verdict = "Possibly Overvalued"
        verdict_color = "red"

    return {"score": score, "verdict": verdict, "verdict_color": verdict_color, "reasons": reasons}


# ---------------------------------------------------------------------------
# Stock comparison
# ---------------------------------------------------------------------------


def compare_stocks(symbols: list[str]) -> dict:
    """Fetch data for each symbol and return a side-by-side comparison dict."""
    result = {}
    for sym in symbols:
        sym = sym.upper()
        try:
            info = fetch_stock_info(sym)
            technicals = compute_technicals(sym)
            recommendation = generate_recommendation(info, technicals)
            uv = undervalued_score(info)
            result[sym] = {
                "info": info,
                "technicals": technicals,
                "recommendation": recommendation,
                "undervalued": uv,
            }
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.warning("Error fetching %s: %s", sym, exc)
            result[sym] = {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001 – network / API failures
            logger.warning("Unexpected error fetching %s: %s", sym, exc)
            result[sym] = {"error": str(exc)}
    return result


# ---------------------------------------------------------------------------
# Watchlist helpers
# ---------------------------------------------------------------------------


def get_watchlist() -> list[dict]:
    conn = get_db()
    rows = conn.execute("SELECT id, symbol, added_at FROM watchlist ORDER BY added_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_to_watchlist(symbol: str) -> dict:
    symbol = symbol.upper().strip()
    conn = get_db()
    try:
        conn.execute("INSERT INTO watchlist (symbol) VALUES (?)", (symbol,))
        conn.commit()
        return {"success": True, "symbol": symbol}
    except sqlite3.IntegrityError:
        return {"success": False, "error": f"{symbol} is already on your watchlist"}
    finally:
        conn.close()


def remove_from_watchlist(symbol: str) -> dict:
    symbol = symbol.upper().strip()
    conn = get_db()
    conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol,))
    # Cascade: also remove all alerts for this symbol
    deleted_alerts = conn.execute(
        "SELECT COUNT(*) FROM alerts WHERE symbol = ?", (symbol,)
    ).fetchone()[0]
    conn.execute("DELETE FROM alerts WHERE symbol = ?", (symbol,))
    conn.commit()
    conn.close()
    return {"success": True, "alerts_removed": deleted_alerts}


# ---------------------------------------------------------------------------
# Alert helpers
# ---------------------------------------------------------------------------


def get_alerts() -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT id, symbol, alert_type, price, triggered, created_at FROM alerts ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_alert(symbol: str, alert_type: str, price: float) -> dict:
    symbol = symbol.upper().strip()
    if alert_type not in ("above", "below"):
        return {"success": False, "error": "alert_type must be 'above' or 'below'"}
    conn = get_db()
    conn.execute(
        "INSERT INTO alerts (symbol, alert_type, price) VALUES (?, ?, ?)",
        (symbol, alert_type, price),
    )
    conn.commit()
    conn.close()
    return {"success": True}


def delete_alert(alert_id: int) -> dict:
    conn = get_db()
    conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()
    return {"success": True}


def check_alerts() -> list[dict]:
    """
    Check all untriggered alerts against current prices.
    Returns a list of triggered alert dicts.
    """
    conn = get_db()
    rows = conn.execute(
        "SELECT id, symbol, alert_type, price FROM alerts WHERE triggered = 0"
    ).fetchall()
    conn.close()

    triggered = []
    for row in rows:
        try:
            ticker = yf.Ticker(row["symbol"])
            current = ticker.info.get("currentPrice") or ticker.info.get("regularMarketPrice")
            if current is None:
                continue
            current = float(current)
            fired = (row["alert_type"] == "above" and current >= row["price"]) or (
                row["alert_type"] == "below" and current <= row["price"]
            )
            if fired:
                conn = get_db()
                conn.execute("UPDATE alerts SET triggered = 1 WHERE id = ?", (row["id"],))
                conn.commit()
                conn.close()
                triggered.append(
                    {
                        "symbol": row["symbol"],
                        "alert_type": row["alert_type"],
                        "target_price": row["price"],
                        "current_price": current,
                        "message": (
                            f"{row['symbol']} is now ${current:.2f} "
                            f"({'above' if row['alert_type'] == 'above' else 'below'} "
                            f"your target of ${row['price']:.2f})"
                        ),
                    }
                )
        except (ValueError, TypeError, AttributeError) as exc:
            logger.warning("Alert check failed for %s: %s", row["symbol"], exc)
        except Exception as exc:  # noqa: BLE001 – network / API failures
            logger.warning("Alert check unexpected error for %s: %s", row["symbol"], exc)
    return triggered

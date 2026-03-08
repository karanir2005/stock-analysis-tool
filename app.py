"""Flask application for the Stock Analysis Tool."""

import logging

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

import stock_analyzer as sa

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
CORS(app)

sa.init_db()


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# Stock data endpoints
# ---------------------------------------------------------------------------


@app.route("/api/stock/<symbol>")
def stock_info(symbol):
    """Return fundamental info + technicals + recommendation for one stock."""
    try:
        info = sa.fetch_stock_info(symbol)
        technicals = sa.compute_technicals(symbol)
        rec = sa.generate_recommendation(info, technicals)
        uv = sa.undervalued_score(info)
        return jsonify(
            {
                "info": info,
                "technicals": technicals,
                "recommendation": rec,
                "undervalued": uv,
            }
        )
    except (ValueError, KeyError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # noqa: BLE001 – yfinance network errors
        return jsonify({"error": str(exc)}), 500


@app.route("/api/stock/<symbol>/history")
def stock_history(symbol):
    """Return OHLCV history. Query param: period (1mo/3mo/6mo/1y/2y/5y)."""
    period = request.args.get("period", "6mo")
    allowed = {"1mo", "3mo", "6mo", "1y", "2y", "5y"}
    if period not in allowed:
        return jsonify({"error": "Invalid period"}), 400
    try:
        data = sa.fetch_price_history(symbol, period)
        return jsonify(data)
    except (ValueError, KeyError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # noqa: BLE001 – yfinance network errors
        return jsonify({"error": str(exc)}), 500


@app.route("/api/compare")
def compare():
    """Compare multiple stocks. Query param: symbols=NVDA,AMD"""
    symbols_param = request.args.get("symbols", "")
    symbols = [s.strip() for s in symbols_param.split(",") if s.strip()]
    if len(symbols) < 2:
        return jsonify({"error": "Provide at least 2 symbols separated by commas"}), 400
    if len(symbols) > 5:
        return jsonify({"error": "Maximum 5 symbols allowed"}), 400
    try:
        data = sa.compare_stocks(symbols)
        return jsonify(data)
    except (ValueError, KeyError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # noqa: BLE001 – yfinance network errors
        return jsonify({"error": str(exc)}), 500


# ---------------------------------------------------------------------------
# Watchlist endpoints
# ---------------------------------------------------------------------------


@app.route("/api/watchlist", methods=["GET"])
def watchlist_get():
    return jsonify(sa.get_watchlist())


@app.route("/api/watchlist", methods=["POST"])
def watchlist_add():
    body = request.get_json(force=True, silent=True) or {}
    symbol = body.get("symbol", "").strip()
    if not symbol:
        return jsonify({"error": "symbol is required"}), 400
    result = sa.add_to_watchlist(symbol)
    if not result["success"]:
        return jsonify(result), 409
    return jsonify(result)


@app.route("/api/watchlist/<symbol>", methods=["DELETE"])
def watchlist_remove(symbol):
    return jsonify(sa.remove_from_watchlist(symbol))


# ---------------------------------------------------------------------------
# Alert endpoints
# ---------------------------------------------------------------------------


@app.route("/api/alerts", methods=["GET"])
def alerts_get():
    return jsonify(sa.get_alerts())


@app.route("/api/alerts", methods=["POST"])
def alerts_add():
    body = request.get_json(force=True, silent=True) or {}
    symbol = body.get("symbol", "").strip()
    alert_type = body.get("alert_type", "").strip()
    price = body.get("price")
    if not symbol or not alert_type or price is None:
        return jsonify({"error": "symbol, alert_type, and price are required"}), 400
    try:
        price = float(price)
    except (TypeError, ValueError):
        return jsonify({"error": "price must be a number"}), 400
    result = sa.add_alert(symbol, alert_type, price)
    if not result["success"]:
        return jsonify(result), 400
    return jsonify(result)


@app.route("/api/alerts/<int:alert_id>", methods=["DELETE"])
def alerts_delete(alert_id):
    return jsonify(sa.delete_alert(alert_id))


@app.route("/api/alerts/check", methods=["GET"])
def alerts_check():
    """Check all active alerts against live prices."""
    triggered = sa.check_alerts()
    return jsonify({"triggered": triggered})


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    app.run(debug=False, port=5000)

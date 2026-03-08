"""Tests for the stock analysis tool."""

import os
import sqlite3
import sys
import unittest
from unittest.mock import MagicMock, patch

# Ensure the project root is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Use an in-memory DB for tests
os.environ["DB_PATH"] = ":memory:"

import stock_analyzer as sa  # noqa: E402  (import after env var)


class TestUndervaluedScore(unittest.TestCase):
    """Unit tests for the undervalued scoring function."""

    def test_low_pe_and_peg_scores_high(self):
        info = {
            "pe_ratio": 10,
            "sector": "Technology",   # avg ~35
            "peg_ratio": 0.8,
            "pb_ratio": 1.5,
            "52w_high": 200,
            "52w_low": 80,
            "current_price": 100,
            "return_on_equity": 0.20,
            "debt_to_equity": 25,
        }
        result = sa.undervalued_score(info)
        self.assertGreater(result["score"], 60)
        self.assertEqual(result["verdict"], "Likely Undervalued")

    def test_high_pe_scores_low(self):
        info = {
            "pe_ratio": 100,
            "sector": "Technology",
            "peg_ratio": 3,
            "pb_ratio": 8,
            "52w_high": 200,
            "52w_low": 80,
            "current_price": 195,  # near 52-week high
            "return_on_equity": None,
            "debt_to_equity": 200,
        }
        result = sa.undervalued_score(info)
        self.assertLess(result["score"], 55)

    def test_missing_values_handled_gracefully(self):
        # Should not raise even with all None values
        result = sa.undervalued_score({})
        self.assertIn("score", result)
        self.assertIn("verdict", result)
        self.assertIn("reasons", result)

    def test_score_clamped_0_100(self):
        # Extremely favorable values – score should not exceed 100
        info = {
            "pe_ratio": 1,
            "sector": "Technology",
            "peg_ratio": 0.1,
            "pb_ratio": 0.1,
            "52w_high": 300,
            "52w_low": 10,
            "current_price": 11,
            "return_on_equity": 0.99,
            "debt_to_equity": 0,
        }
        result = sa.undervalued_score(info)
        self.assertLessEqual(result["score"], 100)
        self.assertGreaterEqual(result["score"], 0)


class TestGenerateRecommendation(unittest.TestCase):
    """Unit tests for the recommendation engine."""

    def _make_info(self, **kwargs):
        base = {
            "current_price": 100,
            "analyst_target": 120,
            "pe_ratio": 15,
        }
        base.update(kwargs)
        return base

    def _make_tech(self, **kwargs):
        base = {
            "rsi": 45,
            "macd": 1.0,
            "macd_signal": 0.5,
            "sma_50": 95,
            "sma_200": 90,
            "current_price": 100,
        }
        base.update(kwargs)
        return base

    def test_strong_buy_conditions(self):
        info = self._make_info(pe_ratio=10, analyst_target=150)
        tech = self._make_tech(rsi=25, macd=2.0, macd_signal=0.5)
        rec = sa.generate_recommendation(info, tech)
        self.assertIn(rec["action"], ("BUY", "STRONG BUY"))
        self.assertGreater(rec["score"], 0)

    def test_oversold_rsi_is_bullish(self):
        info = self._make_info()
        tech = self._make_tech(rsi=20)
        rec = sa.generate_recommendation(info, tech)
        labels = [s["label"] for s in rec["signals"]]
        self.assertTrue(any("oversold" in lbl.lower() for lbl in labels))

    def test_overbought_rsi_is_bearish(self):
        info = self._make_info()
        tech = self._make_tech(rsi=80)
        rec = sa.generate_recommendation(info, tech)
        labels = [s["label"] for s in rec["signals"]]
        self.assertTrue(any("overbought" in lbl.lower() for lbl in labels))

    def test_missing_technicals_still_returns_action(self):
        rec = sa.generate_recommendation({}, {})
        self.assertIn("action", rec)
        self.assertIn(rec["action"], ("STRONG BUY", "BUY", "HOLD", "SELL", "STRONG SELL"))

    def test_hold_for_neutral_signals(self):
        info = self._make_info(analyst_target=100, pe_ratio=25)
        # price above both SMAs (neutral/bullish MA), RSI neutral, MACD barely bearish
        tech = self._make_tech(rsi=50, macd=0, macd_signal=0.01, sma_50=95, sma_200=90)
        rec = sa.generate_recommendation(info, tech)
        self.assertIn(rec["action"], ("HOLD", "BUY", "STRONG BUY"))


class TestSafeFloat(unittest.TestCase):
    def test_none_returns_none(self):
        self.assertIsNone(sa._safe_float(None))

    def test_nan_returns_none(self):
        import math
        self.assertIsNone(sa._safe_float(float("nan")))

    def test_inf_returns_none(self):
        self.assertIsNone(sa._safe_float(float("inf")))

    def test_valid_float(self):
        self.assertAlmostEqual(sa._safe_float(3.14), 3.14)

    def test_string_number(self):
        self.assertAlmostEqual(sa._safe_float("42.5"), 42.5)

    def test_invalid_string(self):
        self.assertIsNone(sa._safe_float("abc"))


class TestWatchlistDB(unittest.TestCase):
    """Integration tests for watchlist persistence using a temp SQLite file."""

    def setUp(self):
        import tempfile
        self._db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._db_file.close()
        sa.DB_PATH = self._db_file.name
        sa.init_db()

    def tearDown(self):
        os.unlink(self._db_file.name)
        sa.DB_PATH = ":memory:"

    def test_add_and_get_watchlist(self):
        sa.add_to_watchlist("AAPL")
        wl = sa.get_watchlist()
        symbols = [w["symbol"] for w in wl]
        self.assertIn("AAPL", symbols)

    def test_duplicate_add_returns_error(self):
        sa.add_to_watchlist("MSFT")
        result = sa.add_to_watchlist("MSFT")
        self.assertFalse(result["success"])

    def test_remove_from_watchlist(self):
        sa.add_to_watchlist("GOOG")
        sa.remove_from_watchlist("GOOG")
        wl = sa.get_watchlist()
        symbols = [w["symbol"] for w in wl]
        self.assertNotIn("GOOG", symbols)

    def test_symbol_uppercased(self):
        sa.add_to_watchlist("nvda")
        wl = sa.get_watchlist()
        symbols = [w["symbol"] for w in wl]
        self.assertIn("NVDA", symbols)


class TestAlertsDB(unittest.TestCase):
    """Integration tests for alert CRUD operations."""

    def setUp(self):
        import tempfile
        self._db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._db_file.close()
        sa.DB_PATH = self._db_file.name
        sa.init_db()

    def tearDown(self):
        os.unlink(self._db_file.name)
        sa.DB_PATH = ":memory:"

    def test_add_and_get_alert(self):
        sa.add_alert("TSLA", "above", 300.0)
        alerts = sa.get_alerts()
        self.assertTrue(any(a["symbol"] == "TSLA" for a in alerts))

    def test_invalid_alert_type(self):
        result = sa.add_alert("TSLA", "sideways", 100.0)
        self.assertFalse(result["success"])

    def test_delete_alert(self):
        sa.add_alert("AMD", "below", 50.0)
        alerts = sa.get_alerts()
        amd_alert = next(a for a in alerts if a["symbol"] == "AMD")
        sa.delete_alert(amd_alert["id"])
        alerts_after = sa.get_alerts()
        self.assertFalse(any(a["id"] == amd_alert["id"] for a in alerts_after))


class TestRsiComputation(unittest.TestCase):
    def test_rsi_returns_none_for_short_series(self):
        import pandas as pd
        closes = pd.Series([10.0, 11.0, 10.5])
        result = sa._compute_rsi(closes)
        self.assertIsNone(result)

    def test_rsi_within_bounds(self):
        import pandas as pd
        import numpy as np
        rng = np.random.default_rng(42)
        prices = pd.Series(100 + np.cumsum(rng.normal(0, 1, 60)))
        result = sa._compute_rsi(prices)
        self.assertIsNotNone(result)
        self.assertGreater(result, 0)
        self.assertLess(result, 100)


class TestMacdComputation(unittest.TestCase):
    def test_macd_returns_none_for_short_series(self):
        import pandas as pd
        closes = pd.Series([10.0] * 10)
        macd, signal, hist = sa._compute_macd(closes)
        self.assertIsNone(macd)
        self.assertIsNone(signal)
        self.assertIsNone(hist)

    def test_macd_returns_values_for_long_series(self):
        import pandas as pd
        import numpy as np
        rng = np.random.default_rng(0)
        prices = pd.Series(100 + np.cumsum(rng.normal(0, 1, 100)))
        macd, signal, hist = sa._compute_macd(prices)
        self.assertIsNotNone(macd)
        self.assertIsNotNone(signal)


class TestFlaskAPI(unittest.TestCase):
    """Smoke tests for the Flask API endpoints (using mocked yfinance data)."""

    def setUp(self):
        import app as flask_app
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()

    def _mock_ticker(self, symbol):
        mock = MagicMock()
        mock.info = {
            "currentPrice": 100.0,
            "longName": f"{symbol} Inc.",
            "sector": "Technology",
            "industry": "Semiconductors",
            "marketCap": 1e12,
            "trailingPE": 25.0,
            "forwardPE": 20.0,
            "priceToBook": 5.0,
            "pegRatio": 1.2,
            "dividendYield": 0.01,
            "beta": 1.1,
            "fiftyTwoWeekHigh": 150.0,
            "fiftyTwoWeekLow": 80.0,
            "averageVolume": 1e7,
            "revenueGrowth": 0.15,
            "earningsGrowth": 0.20,
            "profitMargins": 0.25,
            "debtToEquity": 40.0,
            "returnOnEquity": 0.30,
            "freeCashflow": 5e9,
            "targetMeanPrice": 130.0,
            "recommendationKey": "buy",
            "longBusinessSummary": "A test company.",
        }
        import pandas as pd
        import numpy as np
        dates = pd.date_range("2024-01-01", periods=200)
        rng = np.random.default_rng(1)
        prices = 100 + np.cumsum(rng.normal(0, 1, 200))
        mock.history.return_value = pd.DataFrame({
            "Open": prices,
            "High": prices + 1,
            "Low": prices - 1,
            "Close": prices,
            "Volume": [1e6] * 200,
            "Date": dates,
        }).set_index("Date")
        return mock

    @patch("yfinance.Ticker")
    def test_stock_info_endpoint(self, MockTicker):
        MockTicker.side_effect = lambda sym: self._mock_ticker(sym)
        resp = self.client.get("/api/stock/NVDA")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("info", data)
        self.assertIn("technicals", data)
        self.assertIn("recommendation", data)
        self.assertIn("undervalued", data)

    @patch("yfinance.Ticker")
    def test_compare_endpoint(self, MockTicker):
        MockTicker.side_effect = lambda sym: self._mock_ticker(sym)
        resp = self.client.get("/api/compare?symbols=NVDA,AMD")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("NVDA", data)
        self.assertIn("AMD", data)

    def test_compare_requires_two_symbols(self):
        resp = self.client.get("/api/compare?symbols=NVDA")
        self.assertEqual(resp.status_code, 400)

    def test_compare_limits_to_five(self):
        resp = self.client.get("/api/compare?symbols=A,B,C,D,E,F")
        self.assertEqual(resp.status_code, 400)

    def test_watchlist_post_missing_symbol(self):
        resp = self.client.post(
            "/api/watchlist",
            json={},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_alerts_post_invalid_price(self):
        resp = self.client.post(
            "/api/alerts",
            json={"symbol": "AAPL", "alert_type": "above", "price": "not-a-number"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    @patch("yfinance.Ticker")
    def test_stock_history_endpoint(self, MockTicker):
        MockTicker.side_effect = lambda sym: self._mock_ticker(sym)
        resp = self.client.get("/api/stock/NVDA/history?period=1mo")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIsInstance(data, list)

    def test_stock_history_invalid_period(self):
        resp = self.client.get("/api/stock/NVDA/history?period=invalid")
        self.assertEqual(resp.status_code, 400)

    def test_index_page_renders(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Stock Analysis", resp.data)


if __name__ == "__main__":
    unittest.main()

# Stock Analysis Tool 📈

A data-driven web application for analyzing, comparing, and tracking stocks — built with Python/Flask and Chart.js.

![Stock Analysis Tool](https://github.com/user-attachments/assets/363cef76-e7cd-44be-afdc-654b8ecf7d34)

## Features

| Feature | Description |
|---|---|
| **Stock Analyser** | Fetch live fundamentals, technicals, and a buy/sell/hold recommendation for any ticker |
| **Side-by-side Comparison** | Compare 2-5 stocks (e.g. NVDA vs AMD) with a "Best Pick" badge for the most attractive option |
| **Undervalued Score** | 0-100 score based on P/E vs sector average, PEG, P/B, 52-week range, ROE, and debt ratios |
| **Buy/Sell Recommendations** | Signal-based engine using RSI, MACD, moving averages, and analyst targets |
| **Watchlist** | Persist stocks you want to track with one click |
| **Price Alerts** | Set above/below price alerts and check them against live prices on demand |
| **Interactive Price Chart** | 1mo – 5y OHLCV history rendered with Chart.js |

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the app
python app.py

# 3. Open http://localhost:5000 in your browser
```

## Running Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

## Tech Stack

- **Backend**: Python 3.12, Flask 3, yfinance, pandas, numpy
- **Frontend**: Vanilla HTML/CSS/JavaScript, Chart.js
- **Storage**: SQLite (watchlist + alerts)
- **Data**: Yahoo Finance via yfinance

## Project Layout

```
stock-analysis-tool/
├── app.py               # Flask routes
├── stock_analyzer.py    # Core analysis logic (technicals, scoring, DB)
├── requirements.txt
├── templates/
│   └── index.html       # Single-page UI
├── static/
│   ├── css/style.css
│   └── js/app.js
└── tests/
    └── test_stock_analyzer.py
```

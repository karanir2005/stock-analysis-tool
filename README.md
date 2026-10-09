# stock-analysis-tool

Turns a Wealthsimple holdings export into a portfolio review and a hosted dashboard, using free data only:
Bank of Canada exchange rates and Yahoo Finance (via `yfinance`).

```
pip install -r requirements.txt
python analyze.py            # newest data/holdings-report-*.csv; --fx to override the rate
python build_dashboard.py    # needs data/recommendations.json
```

Or in Claude Code, export a fresh CSV into `data/` and run `/review-portfolio`. It reruns the
numbers, researches each holding, updates the calls and republishes the dashboard.

`data/` is gitignored because exports contain account numbers.

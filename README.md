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

## MCP server

`mcp_server.py` exposes the exports as read-only MCP tools: holdings, allocation, concentration
(10% cap check), comparison of two exports, current calls, and live quotes. There are no credentials;
it only reads files in `data/` plus public market data.

- **Claude Code:** registered in `.mcp.json`. Approve `wealthsimple-portfolio` when prompted on the next start.
- **Claude Desktop:** add this to `claude_desktop_config.json`, then fully quit the app (tray icon → Quit) and reopen it.
  The Microsoft Store version keeps the file in
  `%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\`; the regular installer uses `%APPDATA%\Claude\`.
  Use the full path to the Python that has `mcp` and `yfinance` installed:

```json
{
  "mcpServers": {
    "wealthsimple-portfolio": {
      "command": "C:\\Users\\rushi\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe",
      "args": ["C:\\Users\\rushi\\Desktop\\Folders\\Code\\stock-analysis-tool\\mcp_server.py"]
    }
  }
}
```

`data/` is gitignored because exports contain account numbers.

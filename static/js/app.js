/* ================================================================
   Stock Analysis Tool – Frontend JavaScript
   ================================================================ */

"use strict";

// ---- Shared state ----
let priceChart = null;
let currentSymbol = null;

// ---- Tab switching ----
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-section").forEach((s) => {
      s.classList.remove("active");
      s.classList.add("hidden");
    });
    btn.classList.add("active");
    const target = document.getElementById(`tab-${btn.dataset.tab}`);
    target.classList.remove("hidden");
    target.classList.add("active");
    if (btn.dataset.tab === "watchlist") loadWatchlist();
  });
});

// ============================================================
// Utility helpers
// ============================================================

function fmt(v, prefix = "", suffix = "", decimals = 2) {
  if (v == null) return "N/A";
  return `${prefix}${Number(v).toFixed(decimals)}${suffix}`;
}

function fmtLargeNumber(v) {
  if (v == null) return "N/A";
  const abs = Math.abs(v);
  if (abs >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
  if (abs >= 1e9)  return `$${(v / 1e9).toFixed(2)}B`;
  if (abs >= 1e6)  return `$${(v / 1e6).toFixed(2)}M`;
  return `$${v.toFixed(2)}`;
}

function fmtPct(v, multiply = false) {
  if (v == null) return "N/A";
  const val = multiply ? v * 100 : v;
  return `${val.toFixed(2)}%`;
}

function show(id)  { document.getElementById(id).classList.remove("hidden"); }
function hide(id)  { document.getElementById(id).classList.add("hidden"); }
function el(id)    { return document.getElementById(id); }
function setHtml(id, html) { el(id).innerHTML = html; }
function setText(id, txt)  { el(id).textContent = txt; }

function showError(containerId, msg) {
  const e = el(containerId);
  e.textContent = msg;
  e.classList.remove("hidden");
}

function clearError(containerId) {
  el(containerId).classList.add("hidden");
  el(containerId).textContent = "";
}

function signalColor(bullish) {
  if (bullish === true)  return "#3fb950";
  if (bullish === false) return "#f85149";
  return "#e3b341";
}

function recColors(action) {
  const map = {
    "STRONG BUY":  { bg: "#1a3d1a", color: "#3fb950" },
    "BUY":         { bg: "#1b3a25", color: "#7fda98" },
    "HOLD":        { bg: "#3d3618", color: "#e3b341" },
    "SELL":        { bg: "#3d1d1d", color: "#f97171" },
    "STRONG SELL": { bg: "#3a0f0f", color: "#f85149" },
  };
  return map[action] || { bg: "#1c2430", color: "#c9d1d9" };
}

// ============================================================
// ANALYZE TAB
// ============================================================

el("analyze-btn").addEventListener("click", () => analyzeStock());
el("analyze-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") analyzeStock();
});

async function analyzeStock() {
  const symbol = el("analyze-input").value.trim().toUpperCase();
  if (!symbol) return;
  currentSymbol = symbol;

  clearError("analyze-error");
  hide("analyze-result");
  show("analyze-loading");

  try {
    const [dataRes, histRes] = await Promise.all([
      fetch(`/api/stock/${symbol}`),
      fetch(`/api/stock/${symbol}/history?period=${el("period-select").value}`),
    ]);
    const data = await dataRes.json();
    const history = await histRes.json();

    if (data.error) throw new Error(data.error);

    renderAnalyze(data, history);
    show("analyze-result");
  } catch (err) {
    showError("analyze-error", `Error: ${err.message}`);
  } finally {
    hide("analyze-loading");
  }
}

el("period-select").addEventListener("change", () => {
  if (currentSymbol) analyzeStock();
});

function renderAnalyze(data, history) {
  const { info, technicals, recommendation, undervalued } = data;

  // Header
  setText("a-name", info.name || info.symbol);
  setText("a-sector",   info.sector   || "");
  setText("a-industry", info.industry || "");
  setText("a-price", info.current_price != null ? `$${info.current_price.toFixed(2)}` : "N/A");

  const recColors_ = recColors(recommendation.action);
  const badge = el("a-rec-badge");
  badge.textContent = recommendation.action;
  badge.style.background = recColors_.bg;
  badge.style.color = recColors_.color;

  // Fundamentals table
  const funRows = [
    ["Market Cap",      fmtLargeNumber(info.market_cap)],
    ["P/E (TTM)",       fmt(info.pe_ratio, "", "x")],
    ["Forward P/E",     fmt(info.forward_pe, "", "x")],
    ["P/B Ratio",       fmt(info.pb_ratio, "", "x")],
    ["PEG Ratio",       fmt(info.peg_ratio, "", "x")],
    ["Dividend Yield",  fmtPct(info.dividend_yield, true)],
    ["Beta",            fmt(info.beta)],
    ["Profit Margin",   fmtPct(info.profit_margin, true)],
    ["Revenue Growth",  fmtPct(info.revenue_growth, true)],
    ["ROE",             fmtPct(info.return_on_equity, true)],
    ["Debt/Equity",     fmt(info.debt_to_equity)],
    ["52w High",        fmt(info["52w_high"], "$")],
    ["52w Low",         fmt(info["52w_low"], "$")],
    ["Analyst Target",  fmt(info.analyst_target, "$")],
  ];
  setHtml("a-fundamentals", funRows.map(([k, v]) =>
    `<tr><td>${k}</td><td>${v}</td></tr>`).join(""));

  // Technicals table
  const techRows = [
    ["RSI (14)",       fmt(technicals.rsi)],
    ["MACD",           fmt(technicals.macd)],
    ["MACD Signal",    fmt(technicals.macd_signal)],
    ["MACD Hist",      fmt(technicals.macd_histogram)],
    ["SMA 20",         fmt(technicals.sma_20, "$")],
    ["SMA 50",         fmt(technicals.sma_50, "$")],
    ["SMA 200",        fmt(technicals.sma_200, "$")],
  ];
  setHtml("a-technicals", techRows.map(([k, v]) =>
    `<tr><td>${k}</td><td>${v}</td></tr>`).join(""));

  // Undervalued
  const uvBadge = el("a-uv-score");
  uvBadge.textContent = `${undervalued.score}/100`;
  uvBadge.style.background = undervalued.verdict_color === "green"
    ? "#1a3d1a" : undervalued.verdict_color === "red" ? "#3a0f0f" : "#3d3618";
  uvBadge.style.color = undervalued.verdict_color === "green"
    ? "#3fb950" : undervalued.verdict_color === "red" ? "#f85149" : "#e3b341";

  const uvVerdict = el("a-uv-verdict");
  uvVerdict.textContent = undervalued.verdict;
  uvVerdict.style.color = undervalued.verdict_color === "green"
    ? "#3fb950" : undervalued.verdict_color === "red" ? "#f85149" : "#e3b341";

  setHtml("a-uv-reasons", undervalued.reasons.map((r) => `<li>${r}</li>`).join("") || "<li>N/A</li>");

  // Signals
  setHtml(
    "a-signals",
    recommendation.signals.map((s) =>
      `<div class="signal-chip">
        <span class="signal-dot" style="background:${signalColor(s.bullish)}"></span>
        <span>${s.label}</span>
        <strong>${s.value}</strong>
      </div>`
    ).join("")
  );

  // Description
  setText("a-desc", info.description || "No description available.");

  // Price chart
  renderPriceChart(history, info.symbol);
}

function renderPriceChart(history, symbol) {
  const labels = history.map((d) => d.date);
  const prices = history.map((d) => d.close);

  if (priceChart) priceChart.destroy();
  priceChart = new Chart(el("price-chart"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: symbol,
          data: prices,
          borderColor: "#58a6ff",
          backgroundColor: "rgba(88,166,255,0.08)",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.3,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      plugins: {
        legend: { labels: { color: "#c9d1d9" } },
        tooltip: {
          callbacks: {
            label: (ctx) => ` $${ctx.parsed.y.toFixed(2)}`,
          },
        },
      },
      scales: {
        x: { ticks: { color: "#8b949e", maxTicksLimit: 8 }, grid: { color: "#21262d" } },
        y: {
          ticks: { color: "#8b949e", callback: (v) => `$${v.toFixed(0)}` },
          grid: { color: "#21262d" },
        },
      },
    },
  });
}

// Watchlist / Alert from analyze tab
el("a-watch-btn").addEventListener("click", async () => {
  if (!currentSymbol) return;
  const res = await fetch("/api/watchlist", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ symbol: currentSymbol }),
  });
  const data = await res.json();
  if (data.success) {
    el("a-watch-btn").textContent = "✅ Added to Watchlist";
    el("a-watch-btn").disabled = true;
  } else {
    alert(data.error || "Could not add to watchlist.");
  }
});

el("a-alert-btn").addEventListener("click", async () => {
  if (!currentSymbol) return;
  const alertType = el("a-alert-type").value;
  const price = parseFloat(el("a-alert-price").value);
  if (isNaN(price) || price <= 0) { alert("Enter a valid price."); return; }

  const res = await fetch("/api/alerts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ symbol: currentSymbol, alert_type: alertType, price }),
  });
  const data = await res.json();
  if (data.success) {
    alert(`Alert set: notify when ${currentSymbol} goes ${alertType} $${price.toFixed(2)}`);
    el("a-alert-price").value = "";
  } else {
    alert(data.error || "Could not set alert.");
  }
});

// ============================================================
// COMPARE TAB
// ============================================================

el("compare-btn").addEventListener("click", () => compareStocks());
el("compare-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") compareStocks();
});

async function compareStocks() {
  const raw = el("compare-input").value.trim();
  if (!raw) return;
  const symbols = raw.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
  if (symbols.length < 2) {
    showError("compare-error", "Please enter at least 2 stock symbols separated by commas.");
    return;
  }

  clearError("compare-error");
  hide("compare-result");
  show("compare-loading");

  try {
    const res = await fetch(`/api/compare?symbols=${symbols.join(",")}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    renderCompare(data);
    show("compare-result");
  } catch (err) {
    showError("compare-error", `Error: ${err.message}`);
  } finally {
    hide("compare-loading");
  }
}

function renderCompare(data) {
  const symbols = Object.keys(data);

  // Find winner by undervalued score among symbols without errors
  const valid = symbols.filter((s) => !data[s].error);
  let winner = null;
  if (valid.length) {
    winner = valid.reduce((best, s) =>
      (data[s].undervalued?.score || 0) > (data[best]?.undervalued?.score || 0) ? s : best
    );
  }

  const cards = symbols.map((sym) => {
    const d = data[sym];
    if (d.error) {
      return `<div class="compare-card">
        <h3>${sym}</h3>
        <p style="color:#f85149">Error: ${d.error}</p>
      </div>`;
    }

    const { info, recommendation, undervalued } = d;
    const isWinner = sym === winner;
    const rc = recColors(recommendation.action);

    const rows = [
      ["Price",          info.current_price != null ? `$${info.current_price.toFixed(2)}` : "N/A"],
      ["Market Cap",     fmtLargeNumber(info.market_cap)],
      ["P/E",            fmt(info.pe_ratio, "", "x")],
      ["Forward P/E",    fmt(info.forward_pe, "", "x")],
      ["PEG",            fmt(info.peg_ratio, "", "x")],
      ["P/B",            fmt(info.pb_ratio, "", "x")],
      ["Dividend Yield", fmtPct(info.dividend_yield, true)],
      ["Revenue Growth", fmtPct(info.revenue_growth, true)],
      ["Profit Margin",  fmtPct(info.profit_margin, true)],
      ["Beta",           fmt(info.beta)],
      ["ROE",            fmtPct(info.return_on_equity, true)],
      ["RSI",            fmt(d.technicals?.rsi)],
      ["Analyst Target", fmt(info.analyst_target, "$")],
      ["UV Score",       `${undervalued.score}/100`],
    ];

    return `<div class="compare-card ${isWinner ? "compare-winner" : ""}">
      <h3>${info.name || sym} ${isWinner ? '<span class="winner-label">⭐ Best Pick</span>' : ""}</h3>
      <div class="sub">${sym} &bull; ${info.sector || "N/A"}</div>
      <div class="rec-badge" style="background:${rc.bg};color:${rc.color};display:inline-block;padding:4px 14px;border-radius:16px;font-weight:700;margin-bottom:14px">
        ${recommendation.action}
      </div>
      <table class="compare-table">
        <tbody>${rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join("")}</tbody>
      </table>
    </div>`;
  });

  setHtml("compare-result", `<div class="compare-grid">${cards.join("")}</div>`);
}

// ============================================================
// WATCHLIST TAB
// ============================================================

async function loadWatchlist() {
  const [wlRes, alertsRes] = await Promise.all([
    fetch("/api/watchlist"),
    fetch("/api/alerts"),
  ]);
  const watchlist = await wlRes.json();
  const alerts = await alertsRes.json();

  renderWatchlist(watchlist);
  renderAlerts(alerts);
}

function renderWatchlist(items) {
  const container = el("watchlist-container");
  if (!items.length) {
    container.innerHTML = '<p class="empty-msg">Your watchlist is empty. Search for a stock and add it!</p>';
    return;
  }
  container.innerHTML = items.map((item) =>
    `<div class="watchlist-item" id="wl-${item.symbol}">
      <div>
        <span class="sym">${item.symbol}</span>
        <div class="details">Added ${item.added_at?.substring(0, 10) || ""}</div>
      </div>
      <div class="watchlist-actions">
        <button class="btn-sm" onclick="quickAnalyze('${item.symbol}')">🔍 Analyze</button>
        <button class="btn-sm btn-danger" onclick="removeFromWatchlist('${item.symbol}')">🗑 Remove</button>
      </div>
    </div>`
  ).join("");
}

function renderAlerts(alerts) {
  const container = el("alerts-container");
  if (!alerts.length) {
    container.innerHTML = '<p class="empty-msg">No alerts set.</p>';
    return;
  }
  container.innerHTML = alerts.map((a) =>
    `<div class="alert-item">
      <div class="info">
        <strong>${a.symbol}</strong>
        <span>Price ${a.alert_type} $${Number(a.price).toFixed(2)}</span>
        ${a.triggered ? '<span class="triggered-badge">✅ Triggered</span>' : ""}
      </div>
      <button class="btn-sm btn-danger" onclick="deleteAlert(${a.id})">🗑</button>
    </div>`
  ).join("");
}

async function removeFromWatchlist(symbol) {
  await fetch(`/api/watchlist/${symbol}`, { method: "DELETE" });
  loadWatchlist();
}

async function deleteAlert(id) {
  await fetch(`/api/alerts/${id}`, { method: "DELETE" });
  loadWatchlist();
}

function quickAnalyze(symbol) {
  el("analyze-input").value = symbol;
  document.querySelector('[data-tab="analyze"]').click();
  analyzeStock();
}

// Check Alerts button
el("check-alerts-btn").addEventListener("click", async () => {
  const res = await fetch("/api/alerts/check");
  const data = await res.json();
  const notifDiv = el("alert-notifications");
  if (data.triggered && data.triggered.length > 0) {
    notifDiv.innerHTML = `<h4>🔔 ${data.triggered.length} Alert(s) Triggered</h4>` +
      data.triggered.map((t) => `<div class="notif-item">⚡ ${t.message}</div>`).join("");
    notifDiv.classList.remove("hidden");
  } else {
    notifDiv.innerHTML = "<h4>✅ No alerts triggered right now.</h4>";
    notifDiv.classList.remove("hidden");
  }
  loadWatchlist();
});

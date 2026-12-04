"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ChangeEvent } from "react";
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  Bell,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Clock3,
  Database,
  FileUp,
  Gauge,
  Leaf,
  LoaderCircle,
  Package,
  RefreshCw,
  Recycle,
  ShoppingBasket,
  Sparkles,
  TrendingUp,
  Wheat,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { getBacktest, getForecast, getHealth, uploadSalesCsv } from "@/lib/api";
import type { BacktestResponse, ForecastRecord, ForecastResponse } from "@/types";

function formatDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-SG", {
    day: "numeric",
    month: "short",
  });
}

function formatWape(value: number | null | undefined) {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

export default function Home() {
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [backtest, setBacktest] = useState<BacktestResponse | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const [forecastData, backtestData, health] = await Promise.all([
        getForecast(7),
        getBacktest(28),
        getHealth(),
      ]);
      setForecast(forecastData);
      setBacktest(backtestData);
      setApiOnline(health.status === "ok");
    } catch (err) {
      setApiOnline(false);
      setError(err instanceof Error ? err.message : "Could not connect to SecondServe API.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const chartData = useMemo(() => {
    if (!forecast) return [];
    const grouped = new Map<string, number>();
    forecast.forecasts.forEach((item) => {
      grouped.set(item.date, (grouped.get(item.date) ?? 0) + item.predicted_demand);
    });
    return Array.from(grouped.entries()).map(([date, demand]) => ({
      date: formatDate(date),
      demand: Math.round(demand),
    }));
  }, [forecast]);

  const nextDayRows = useMemo(() => {
    if (!forecast) return [];
    const firstDate = forecast.forecasts[0]?.date;
    return forecast.forecasts
      .filter((item) => item.date === firstDate)
      .sort((a, b) => b.predicted_demand - a.predicted_demand);
  }, [forecast]);

  const totalForecast = forecast?.forecasts.reduce((sum, item) => sum + item.predicted_demand, 0) ?? 0;
  const productCount = new Set(forecast?.forecasts.map((item) => item.product_name) ?? []).size;
  const seasonalMae = backtest?.metrics.seasonal_weekday_median.mae;
  const lastWeekMae = backtest?.metrics.last_week_same_day.mae;
  const maeChange = backtest?.metrics.mae_improvement_vs_last_week;

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploadMessage("");
    setError("");
    setBusy(true);
    try {
      const result = await uploadSalesCsv(file);
      setUploadMessage(`Imported ${result.imported_rows} rows. ${result.total_local_rows} rows now in local history.`);
      if (result.warning) setUploadMessage((current) => `${current} Supabase sync warning: ${result.warning}`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV import failed.");
    } finally {
      setBusy(false);
      event.target.value = "";
    }
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark"><Wheat size={21} strokeWidth={1.8} /></div>
          <div>
            <div className="brand-name">secondserve<span>.</span></div>
            <div className="brand-caption">BAKERY INTELLIGENCE</div>
          </div>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-avatar">DL</div>
          <div className="workspace-copy"><strong>Daily Loaf Bakery</strong><span>Demo workspace</span></div>
          <ChevronDown size={15} className="muted-icon" />
        </div>

        <div className="nav-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a className="nav-item active" href="#overview"><Gauge size={17} />Overview</a>
          <a className="nav-item" href="/forecast"><TrendingUp size={17} />Demand forecast</a>
          <a className="nav-item" href="/production"><ShoppingBasket size={17} />Production planner</a>
          <a className="nav-item" href="/surplus"><Recycle size={17} />Surplus rescue<span className="nav-count">2</span></a>
          <a className="nav-item" href="/performance"><BarChart3 size={17} />Performance</a>
        </nav>

        <div className="sidebar-bottom">
          <div className="impact-card">
            <div className="impact-icon"><Leaf size={17} /></div>
            <strong>Make every batch count.</strong>
            <p>Better forecasts. Smarter production. Less food waste.</p>
          </div>
          <a className="nav-item" href="/data"><Database size={17} />Data & imports</a>
          <a className="nav-item" href="https://www.nea.gov.sg/our-services/waste-management/waste-statistics-and-overall-recycling" target="_blank" rel="noreferrer"><CircleHelp size={17} />About food waste</a>
          <div className="profile-row"><div className="profile-avatar">D</div><div><strong>Demo operator</strong><span>Bakery manager</span></div><ChevronDown size={14} /></div>
        </div>
      </aside>

      <section className="main-area" id="overview">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> <strong>Overview</strong></div>
          <div className="topbar-actions">
            <div className={`connection-pill ${apiOnline ? "online" : apiOnline === false ? "offline" : "pending"}`}>
              <span className="status-dot" />{apiOnline ? "API connected" : apiOnline === false ? "API offline" : "Connecting"}
            </div>
            <button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button>
            <div className="date-chip"><CalendarDays size={15} /> Demo overview</div>
          </div>
        </header>

        <div className="content-wrap">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><Sparkles size={13} /> YOUR DAILY OPERATIONS BRIEF</div>
              <h1>Good morning, team<span>.</span></h1>
              <p>Here&apos;s what demand is telling us. Let&apos;s make today count.</p>
            </div>
            <button className="secondary-button" onClick={() => void refresh()} disabled={busy}>
              {busy ? <LoaderCircle size={16} className="spin" /> : <RefreshCw size={15} />}
              Refresh data
            </button>
          </div>

          {error && <div className="alert error-alert"><Activity size={17} /><div><strong>Could not load live data</strong><span>{error} Start the FastAPI server and check the API URL.</span></div></div>}
          <div className="production-notice"><CheckCircle2 size={16} />Demo workspace. Sales history is synthetic and is not a real bakery's data. Forecasts, production plans and surplus figures are decision support, not measured waste reduction.</div>
          {uploadMessage && <div className="alert success-alert"><CheckCircle2 size={17} /><span>{uploadMessage}</span></div>}

          <section className="metric-grid" aria-label="Key metrics">
            <article className="metric-card feature-metric">
              <div className="metric-top"><span>7-day forecast demand</span><span className="metric-icon green"><TrendingUp size={17} /></span></div>
              <div className="metric-value">{forecast ? Math.round(totalForecast).toLocaleString("en-SG") : "—"}<small> units</small></div>
              <div className="metric-foot"><span className="metric-note"><Activity size={13} /> {forecast?.horizon_days ?? 7} day outlook</span><span className="metric-context">Across all products</span></div>
            </article>
            <article className="metric-card">
              <div className="metric-top"><span>Forecast MAE</span><span className="metric-icon blue"><Gauge size={17} /></span></div>
              <div className="metric-value">{seasonalMae == null ? "—" : seasonalMae.toFixed(1)}<small> units</small></div>
              <div className="metric-foot"><span className="metric-note">Rolling backtest</span><span className="metric-context">Lower is better</span></div>
            </article>
            <article className="metric-card">
              <div className="metric-top"><span>Tracked products</span><span className="metric-icon amber"><Package size={17} /></span></div>
              <div className="metric-value">{productCount || "—"}<small> SKUs</small></div>
              <div className="metric-foot"><span className="metric-note">Bakery catalogue</span><span className="metric-context">Historical sales</span></div>
            </article>
            <article className="metric-card">
              <div className="metric-top"><span>Model vs last week</span><span className="metric-icon violet"><BarChart3 size={17} /></span></div>
              <div className="metric-value">{maeChange == null ? "—" : `${maeChange >= 0 ? "−" : "+"}${Math.abs(maeChange * 100).toFixed(1)}`}<small>{maeChange == null ? "" : "% MAE"}</small></div>
              <div className="metric-foot"><span className="metric-note">{lastWeekMae == null ? "Benchmark unavailable" : `Last-week MAE ${lastWeekMae.toFixed(1)}`}</span><span className="metric-context">{maeChange != null && maeChange > 0 ? "Improvement" : "Compared with baseline"}</span></div>
            </article>
          </section>

          <section className="dashboard-grid" id="forecast">
            <article className="panel forecast-panel">
              <div className="panel-header">
                <div><div className="section-kicker">DEMAND INTELLIGENCE</div><h2>Demand forecast</h2><p>Expected unit sales across your product range</p></div>
                <div className="model-chip"><span /> Seasonal baseline</div>
              </div>
              <div className="chart-legend"><span><i className="legend-swatch" />Predicted demand</span><span className="chart-range-label">Next 7 days</span></div>
              <div className="chart-wrap">
                {chartData.length ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                      <CartesianGrid stroke="#edf0eb" strokeDasharray="4 5" vertical={false} />
                      <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: "#858d83", fontSize: 11 }} dy={10} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fill: "#858d83", fontSize: 11 }} />
                      <Tooltip cursor={{ fill: "#f4f7f1" }} contentStyle={{ borderRadius: 12, border: "1px solid #e6ebe2", boxShadow: "0 8px 24px #20351a12" }} />
                      <Bar dataKey="demand" name="Predicted units" fill="#3f7958" radius={[6, 6, 0, 0]} maxBarSize={42} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : <div className="chart-empty">Forecast data will appear when the API is connected.</div>}
              </div>
              <div className="chart-footnote"><span><Clock3 size={13} /> Updated from latest available sales history</span><span>Units / day</span></div>
            </article>

            <article className="panel model-panel" id="performance">
              <div className="panel-header compact"><div><div className="section-kicker">MODEL HEALTH</div><h2>Forecast quality</h2><p>Chronological holdout evaluation</p></div><div className="round-icon"><Gauge size={18} /></div></div>
              <div className="model-score-block"><div className="score-label">Mean absolute error</div><div className="score-value">{seasonalMae == null ? "—" : seasonalMae.toFixed(1)}<span>units</span></div><div className="score-caption">Average absolute prediction error</div></div>
              <div className="model-stat-list">
                <div><span>WAPE</span><strong>{formatWape(backtest?.metrics.seasonal_weekday_median.wape)}</strong></div>
                <div><span>Test observations</span><strong>{backtest?.metrics.seasonal_weekday_median.observations ?? "—"}</strong></div>
                <div><span>Evaluation window</span><strong>{backtest ? `${backtest.test_days} days` : "—"}</strong></div>
                <div><span>Benchmark</span><strong>Same weekday last week</strong></div>
              </div>
              <div className="model-foot"><CheckCircle2 size={14} /> Time-ordered evaluation · No random split</div>
            </article>
          </section>

          <section className="panel products-panel" id="production">
            <div className="panel-header products-header">
              <div><div className="section-kicker">PRODUCT BREAKDOWN</div><h2>Tomorrow&apos;s demand outlook</h2><p>Predicted sales by product · before inventory optimisation</p></div>
              <a className="text-button" href="/data">Import sales <ArrowUpRight size={14} /></a>
            </div>
            <div className="table-scroll"><table className="data-table"><thead><tr><th>PRODUCT</th><th>EXPECTED DEMAND</th><th>ESTIMATED RANGE</th><th>MODEL METHOD</th><th>SAMPLES</th></tr></thead>
              <tbody>
                {nextDayRows.length ? nextDayRows.map((item: ForecastRecord) => <tr key={item.product_name}><td><div className="product-cell"><span className="product-dot"><Wheat size={14} /></span><strong>{item.product_name}</strong></div></td><td><strong>{Math.round(item.predicted_demand)} units</strong></td><td><span className="range-text">{Math.round(item.lower_bound)} – {Math.round(item.upper_bound)}</span></td><td><span className="method-pill">{item.method.replaceAll("_", " ")}</span></td><td className="history-cell">{item.training_observations} weekday samples</td></tr>) : <tr><td colSpan={5} className="empty-row">Connect the API to load product forecasts.</td></tr>}
              </tbody></table></div>
          </section>

          <section className="bottom-grid">
            <article className="panel import-panel" id="data-upload">
              <div className="panel-header compact"><div><div className="section-kicker">DATA PIPELINE</div><h2>Bring your sales data</h2><p>Import historical sales from a CSV file</p></div><div className="round-icon"><Database size={18} /></div></div>
              <label className="upload-dropzone">
                <input type="file" accept=".csv,text/csv" onChange={handleUpload} disabled={busy} />
                <span className="upload-icon"><FileUp size={21} /></span>
                <strong>Choose a CSV file to upload</strong>
                <span>Required columns: date, product_name, units_sold</span>
                <small>Optional: price, cost, promotion, units_produced, stockout_flag · Max 5 MB</small>
              </label>
              <div className="import-note"><CheckCircle2 size={14} /> Data is validated before it enters the forecasting pipeline.</div>
            </article>
            <article className="panel rescue-panel" id="surplus">
              <div className="panel-header compact"><div><div className="section-kicker">SURPLUS INTELLIGENCE</div><h2>Surplus rescue centre</h2><p>Turn inventory signals into timely action</p></div><a className="text-button" href="/surplus">Open workspace <ArrowUpRight size={13} /></a><div className="round-icon rescue"><Recycle size={18} /></div></div>
              <div className="rescue-preview"><div className="rescue-preview-icon"><Leaf size={20} /></div><div><strong>From forecast to food rescue</strong><span>Analyse current stock, estimate closing surplus, review markdown options and record what happened.</span></div></div>
              <div className="rescue-checklist"><div><CheckCircle2 size={14} /> Demand prediction foundation</div><div><CheckCircle2 size={14} /> Inventory-aware production planning</div><div><Clock3 size={14} /> Surplus and outcome tracking</div></div>
            </article>
          </section>

          <footer className="page-footer"><span>SECONDServe <b>·</b> Build smarter batches, one day at a time.</span><span>Prototype data may be synthetic. Validate before operational use.</span></footer>
        </div>
      </section>
    </main>
  );
}

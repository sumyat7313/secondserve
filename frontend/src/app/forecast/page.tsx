"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Clock3,
  Database,
  Gauge,
  Leaf,
  LoaderCircle,
  Package,
  RefreshCw,
  Recycle,
  ShoppingBasket,
  TrendingUp,
  Wheat,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { getBacktest, getForecast } from "@/lib/api";
import type { BacktestResponse, ForecastRecord, ForecastResponse } from "@/types";

function formatDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-SG", {
    day: "numeric",
    month: "short",
  });
}

function formatNumber(value: number | null | undefined, digits = 1) {
  return value == null ? "—" : value.toLocaleString("en-SG", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function methodLabel(method: string) {
  if (method === "hist_gradient_boosting") return "Gradient boosting";
  if (method.startsWith("weekday_median")) return "Seasonal weekday median";
  return method.replaceAll("_", " ");
}

function modelLabel(model: string | undefined) {
  if (model === "hist_gradient_boosting") return "Gradient-boosted trees";
  if (model === "seasonal_weekday_median") return "Seasonal weekday median";
  return model ? model.replaceAll("_", " ") : "Model selection pending";
}

export default function DemandForecastPage() {
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [backtest, setBacktest] = useState<BacktestResponse | null>(null);
  const [horizon, setHorizon] = useState<7 | 14>(7);
  const [selectedProduct, setSelectedProduct] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState("");

  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const [forecastResult, backtestResult] = await Promise.all([
        getForecast(horizon),
        getBacktest(28),
      ]);
      setForecast(forecastResult);
      setBacktest(backtestResult);
      setLastUpdated(new Date().toLocaleTimeString("en-SG", {
        hour: "2-digit",
        minute: "2-digit",
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load forecast data.");
    } finally {
      setBusy(false);
    }
  }, [horizon]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const productNames = useMemo(() => {
    if (!forecast) return [];
    return Array.from(new Set(forecast.forecasts.map((item) => item.product_name))).sort();
  }, [forecast]);

  const visibleRecords = useMemo(() => {
    if (!forecast) return [];
    return forecast.forecasts
      .filter((item) => selectedProduct === "all" || item.product_name === selectedProduct)
      .sort((a, b) => a.date.localeCompare(b.date) || a.product_name.localeCompare(b.product_name));
  }, [forecast, selectedProduct]);

  const chartData = useMemo(() => {
    if (!visibleRecords.length) return [];
    const grouped = new Map<string, { predicted: number; lower: number; upper: number }>();
    visibleRecords.forEach((record) => {
      const existing = grouped.get(record.date) ?? { predicted: 0, lower: 0, upper: 0 };
      existing.predicted += record.predicted_demand;
      existing.lower += record.lower_bound;
      existing.upper += record.upper_bound;
      grouped.set(record.date, existing);
    });
    return Array.from(grouped.entries()).map(([date, values]) => ({
      date: formatDate(date),
      predicted: Number(values.predicted.toFixed(1)),
      lower: Number(values.lower.toFixed(1)),
      upper: Number(values.upper.toFixed(1)),
    }));
  }, [visibleRecords]);

  const totalDemand = visibleRecords.reduce((sum, item) => sum + item.predicted_demand, 0);
  const averageDailyDemand = horizon > 0 ? totalDemand / horizon : 0;
  const selectedMetrics = backtest?.metrics.selected_model_metrics ?? backtest?.metrics.seasonal_weekday_median;
  const mae = selectedMetrics?.mae;
  const wape = selectedMetrics?.wape;
  const observations = selectedMetrics?.observations;
  const modelComparisonRows = backtest?.model_comparison
    ? Object.entries(backtest.model_comparison.models)
    : [];
  const chosenModel = forecast?.model_selection?.selected_model ?? forecast?.model ?? backtest?.model_comparison?.selected_model;
  const selectionReason = forecast?.model_selection?.selection_reason ?? backtest?.model_comparison?.selection_reason;

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand-lockup" href="/" aria-label="SecondServe overview">
          <div className="brand-mark"><Wheat size={21} strokeWidth={1.8} /></div>
          <div>
            <div className="brand-name">secondserve<span>.</span></div>
            <div className="brand-caption">BAKERY INTELLIGENCE</div>
          </div>
        </a>

        <div className="workspace-switcher">
          <div className="workspace-avatar">DL</div>
          <div className="workspace-copy"><strong>Daily Loaf Bakery</strong><span>Demo workspace</span></div>
          <ChevronDown size={15} className="muted-icon" />
        </div>

        <div className="nav-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a className="nav-item" href="/"><Gauge size={17} />Overview</a>
          <a className="nav-item active" href="/forecast"><TrendingUp size={17} />Demand forecast</a>
          <a className="nav-item" href="/production"><ShoppingBasket size={17} />Production planner</a>
          <a className="nav-item" href="/surplus"><Recycle size={17} />Surplus rescue</a>
          <a className="nav-item" href="/performance"><BarChart3 size={17} />Performance</a>
        </nav>

        <div className="sidebar-bottom">
          <div className="impact-card">
            <div className="impact-icon"><Leaf size={17} /></div>
            <strong>Make every batch count.</strong>
            <p>Better forecasts. Smarter production. Less food waste.</p>
          </div>
          <a className="nav-item" href="/#data-upload"><Database size={17} />Data &amp; imports</a>
          <a className="nav-item" href="https://www.nea.gov.sg/our-services/waste-management/waste-statistics-and-overall-recycling" target="_blank" rel="noreferrer"><CircleHelp size={17} />About food waste</a>
          <div className="profile-row"><div className="profile-avatar">D</div><div><strong>Demo operator</strong><span>Bakery manager</span></div><ChevronDown size={14} /></div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb"><a href="/">Workspace</a><span>/</span><strong>Demand forecast</strong></div>
          <div className="topbar-actions">
            <div className="connection-pill online"><span className="status-dot" />API data</div>
            <button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button>
            <div className="date-chip"><CalendarDays size={15} /> Forecast workspace</div>
          </div>
        </header>

        <div className="content-wrap">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><TrendingUp size={13} /> DEMAND INTELLIGENCE</div>
              <h1>Demand forecast<span>.</span></h1>
              <p>Explore predicted demand by product and planning horizon.</p>
            </div>
            <button className="secondary-button" onClick={() => void refresh()} disabled={busy}>
              {busy ? <LoaderCircle size={16} className="spin" /> : <RefreshCw size={15} />}
              Refresh forecast
            </button>
          </div>

          {error && <div className="alert error-alert"><Activity size={17} /><div><strong>Could not load forecast</strong><span>{error} Check that the FastAPI server is running on port 8000.</span></div></div>}

          <section className="forecast-controls panel">
            <div className="control-copy">
              <span className="section-kicker">FORECAST CONTROLS</span>
              <strong>Choose what to analyse</strong>
              <span>Forecasts refresh from your latest imported sales history.</span>
            </div>
            <div className="control-fields">
              <label className="field-label">Planning horizon
                <select value={horizon} onChange={(event) => setHorizon(Number(event.target.value) as 7 | 14)}>
                  <option value={7}>Next 7 days</option>
                  <option value={14}>Next 14 days</option>
                </select>
              </label>
              <label className="field-label">Product
                <select value={selectedProduct} onChange={(event) => setSelectedProduct(event.target.value)} disabled={!productNames.length}>
                  <option value="all">All bakery products</option>
                  {productNames.map((name) => <option key={name} value={name}>{name}</option>)}
                </select>
              </label>
            </div>
          </section>

          <section className="metric-grid forecast-metrics" aria-label="Forecast summary">
            <article className="metric-card feature-metric">
              <div className="metric-top"><span>Expected demand</span><span className="metric-icon green"><TrendingUp size={17} /></span></div>
              <div className="metric-value">{forecast ? Math.round(totalDemand).toLocaleString("en-SG") : "—"}<small> units</small></div>
              <div className="metric-foot"><span className="metric-note"><Activity size={13} /> {horizon}-day outlook</span><span className="metric-context">{selectedProduct === "all" ? "All products" : "Selected product"}</span></div>
            </article>
            <article className="metric-card">
              <div className="metric-top"><span>Average daily demand</span><span className="metric-icon blue"><BarChart3 size={17} /></span></div>
              <div className="metric-value">{forecast ? formatNumber(averageDailyDemand) : "—"}<small> units/day</small></div>
              <div className="metric-foot"><span className="metric-note">Across selected range</span><span className="metric-context">Mean forecast</span></div>
            </article>
            <article className="metric-card">
              <div className="metric-top"><span>Forecast MAE</span><span className="metric-icon amber"><Gauge size={17} /></span></div>
              <div className="metric-value">{mae == null ? "—" : formatNumber(mae)}<small> units</small></div>
              <div className="metric-foot"><span className="metric-note">Rolling backtest</span><span className="metric-context">Lower is better</span></div>
            </article>
            <article className="metric-card">
              <div className="metric-top"><span>Products in view</span><span className="metric-icon violet"><Package size={17} /></span></div>
              <div className="metric-value">{forecast ? new Set(visibleRecords.map((item) => item.product_name)).size : "—"}<small> SKUs</small></div>
              <div className="metric-foot"><span className="metric-note">Latest sales history</span><span className="metric-context">{lastUpdated ? `Updated ${lastUpdated}` : "Waiting for data"}</span></div>
            </article>
          </section>

          <section className="panel forecast-detail-panel">
            <div className="panel-header">
              <div><div className="section-kicker">PROJECTED UNIT SALES</div><h2>{selectedProduct === "all" ? "Demand across all products" : selectedProduct}</h2><p>Forecast output with an approximate historical-error range.</p></div>
              <div className="model-chip"><span /> {modelLabel(forecast?.model)}</div>
            </div>
            <div className="forecast-chart-legend">
              <span><i className="forecast-legend-dot predicted" />Predicted demand</span>
              <span><i className="forecast-legend-dot bounds" />Lower / upper estimate</span>
            </div>
            <div className="forecast-detail-chart">
              {busy && !forecast ? <div className="chart-empty">Loading forecast data…</div> : chartData.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 12, right: 16, left: -12, bottom: 4 }}>
                    <CartesianGrid stroke="#edf0eb" strokeDasharray="4 5" vertical={false} />
                    <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: "#858d83", fontSize: 11 }} dy={9} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fill: "#858d83", fontSize: 11 }} />
                    <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e6ebe2", boxShadow: "0 8px 24px #20351a12", fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10, paddingTop: 12 }} />
                    <Line type="monotone" dataKey="upper" name="Upper estimate" stroke="#b8c9b5" strokeWidth={1.5} strokeDasharray="5 4" dot={false} />
                    <Line type="monotone" dataKey="lower" name="Lower estimate" stroke="#b8c9b5" strokeWidth={1.5} strokeDasharray="5 4" dot={false} />
                    <Line type="monotone" dataKey="predicted" name="Predicted units" stroke="#3f7958" strokeWidth={3} dot={{ r: 4, fill: "#3f7958", strokeWidth: 0 }} activeDot={{ r: 6 }} />
                  </LineChart>
                </ResponsiveContainer>
              ) : <div className="chart-empty">No forecast records are available. Import sales history and refresh.</div>}
            </div>
            <div className="chart-footnote"><span><Clock3 size={13} /> Last observed sales date: {forecast?.last_observed_date ?? "—"}</span><span>Units / day</span></div>
            {forecast?.interval_note && <p className="forecast-disclaimer">{forecast.interval_note}</p>}
          </section>

          {backtest?.model_comparison && (
            <section className="panel model-comparison-panel">
              <div className="panel-header">
                <div>
                  <div className="section-kicker">AUTOMATIC MODEL SELECTION</div>
                  <h2>Which forecasting model should SecondServe use?</h2>
                  <p>Both models are evaluated using expanding-window chronological backtesting.</p>
                </div>
                <div className="model-chip"><CheckCircle2 size={12} /> {modelLabel(chosenModel)}</div>
              </div>
              <div className="performance-callout">
                <strong>Selected: {modelLabel(chosenModel)}</strong>
                <span>{selectionReason ?? "The selected model is based on historical holdout performance."}</span>
              </div>
              <div className="table-scroll">
                <table className="data-table">
                  <thead><tr><th>MODEL</th><th>MAE</th><th>WAPE</th><th>OBSERVATIONS</th><th>STATUS</th></tr></thead>
                  <tbody>
                    {modelComparisonRows.map(([name, metrics]) => (
                      <tr key={name}>
                        <td><strong>{modelLabel(name)}</strong></td>
                        <td>{metrics.mae == null ? "—" : `${metrics.mae.toFixed(2)} units`}</td>
                        <td>{metrics.wape == null ? "—" : `${(metrics.wape * 100).toFixed(1)}%`}</td>
                        <td>{metrics.observations}</td>
                        <td>{name === chosenModel ? <span className="method-pill">Selected</span> : <span className="history-cell">Compared</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="forecast-disclaimer">
                Gradient boosting is considered only when it has at least {backtest.model_comparison.training_summary.minimum_training_rows} supervised training rows, {backtest.model_comparison.minimum_test_observations} comparable holdout observations, and improves MAE by at least {(backtest.model_comparison.minimum_mae_improvement_required * 100).toFixed(0)}%. This run sampled {backtest.model_comparison.sampled_test_dates} rolling-origin dates across the {backtest.model_comparison.test_days}-day holdout. Otherwise the seasonal baseline remains active.
              </p>
            </section>
          )}

          <section className="panel products-panel forecast-table-panel">
            <div className="panel-header products-header">
              <div><div className="section-kicker">FORECAST DETAIL</div><h2>Product-level demand outlook</h2><p>{visibleRecords.length} forecast records · sorted by date and product</p></div>
              <div className="model-chip"><CheckCircle2 size={12} /> API-generated</div>
            </div>
            <div className="table-scroll">
              <table className="data-table">
                <thead><tr><th>FORECAST DATE</th><th>PRODUCT</th><th>PREDICTED DEMAND</th><th>ESTIMATED RANGE</th><th>METHOD</th><th>HISTORY</th></tr></thead>
                <tbody>
                  {visibleRecords.length ? visibleRecords.map((item: ForecastRecord) => (
                    <tr key={`${item.date}-${item.product_name}`}>
                      <td>{formatDate(item.date)}</td>
                      <td><div className="product-cell"><span className="product-dot"><Wheat size={14} /></span><strong>{item.product_name}</strong></div></td>
                      <td><strong>{Math.round(item.predicted_demand)} units</strong></td>
                      <td><span className="range-text">{Math.round(item.lower_bound)} – {Math.round(item.upper_bound)}</span></td>
                      <td><span className="method-pill">{methodLabel(item.method)}</span></td>
                      <td className="history-cell">{item.training_observations} observations</td>
                    </tr>
                  )) : <tr><td colSpan={6} className="empty-row">No forecast rows to display.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>

          <section className="forecast-bottom-grid">
            <article className="panel forecast-note-panel">
              <div className="panel-header compact"><div><div className="section-kicker">MODEL INTERPRETATION</div><h2>How to read this forecast</h2><p>What the current model is doing.</p></div><div className="round-icon"><Gauge size={18} /></div></div>
              <div className="interpretation-list">
                <div><strong>{modelLabel(chosenModel)}</strong><span>{chosenModel === "hist_gradient_boosting" ? "A pooled gradient-boosted tree model learns from calendar patterns, recent sales lags, rolling demand and product identity." : "Uses recent observations from the same weekday as a robust fallback when the ML model does not meet the validation threshold."}</span></div>
                <div><strong>Chronological model selection</strong><span>Each test date is predicted using a model trained only on earlier dates. The ML model must beat the seasonal baseline by at least 2% MAE to be selected.</span></div>
                <div><strong>Stockout-aware history</strong><span>Records flagged as stockouts are excluded as training targets and censored sales are not used as historical demand features.</span></div>
                <div><strong>Historical-error range</strong><span>Prediction ranges are estimated from rolling backtest residuals. They are approximate, not guarantees.</span></div>
              </div>
            </article>
            <article className="panel forecast-health-panel">
              <div className="panel-header compact"><div><div className="section-kicker">BACKTEST HEALTH</div><h2>Historical model performance</h2><p>Chronological holdout, not random split.</p></div><div className="round-icon"><Activity size={18} /></div></div>
              <div className="model-score-block"><div className="score-label">Weighted absolute percentage error</div><div className="score-value">{wape == null ? "—" : `${(wape * 100).toFixed(1)}%`}</div><div className="score-caption">Lower is better; compare across the same evaluation window.</div></div>
              <div className="model-stat-list">
                <div><span>Mean absolute error</span><strong>{mae == null ? "—" : `${mae.toFixed(2)} units`}</strong></div>
                <div><span>Test observations</span><strong>{observations ?? "—"}</strong></div>
                <div><span>Evaluation dates</span><strong>{backtest ? `${formatDate(backtest.date_from)} – ${formatDate(backtest.date_to)}` : "—"}</strong></div>
                <div><span>Data source</span><strong>{forecast?.data_source ?? "—"}</strong></div>
              </div>
              <div className="model-foot"><CheckCircle2 size={14} /> {backtest?.test_days ?? "—"} days evaluated in time order</div>
            </article>
          </section>

          <footer className="page-footer"><span>SECONDServe <b>·</b> Build smarter batches, one day at a time.</span><span>Forecast estimates are decision support, not guaranteed sales.</span></footer>
        </div>
      </section>
    </main>
  );
}

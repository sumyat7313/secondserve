"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Bell,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Database,
  Gauge,
  Leaf,
  LoaderCircle,
  Package,
  RefreshCw,
  Recycle,
  TrendingUp,
  Wheat,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { getPerformanceAnalytics } from "@/lib/api";
import type { PerformanceAnalyticsResponse } from "@/types";

function shortDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-SG", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function percent(value: number | null | undefined) {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function signedPercent(value: number | null | undefined) {
  if (value == null) return "—";
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}${Math.abs(value * 100).toFixed(1)}%`;
}

function number(value: number | null | undefined) {
  return value == null ? "—" : Math.round(value).toLocaleString("en-SG");
}

function money(value: number | null | undefined) {
  return value == null ? "—" : `$${value.toLocaleString("en-SG", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export default function PerformancePage() {
  const [report, setReport] = useState<PerformanceAnalyticsResponse | null>(null);
  const [testDays, setTestDays] = useState(28);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async (days: number) => {
    setBusy(true);
    setError("");
    try {
      const result = await getPerformanceAnalytics(days);
      setReport(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load performance analytics.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void refresh(testDays);
  }, [refresh, testDays]);

  const forecastChart = useMemo(() => {
    if (!report) return [];
    return [
      {
        model: "SecondServe",
        mae: report.forecast_performance.model_metrics.mae ?? 0,
      },
      {
        model: "Last-week baseline",
        mae: report.forecast_performance.baseline_metrics.mae ?? 0,
      },
    ];
  }, [report]);

  const policyChart = useMemo(() => {
    if (!report) return [];
    return [
      {
        policy: "Last-week baseline",
        leftovers: report.policy_simulation.baseline.simulated_leftover_units,
        stockouts: report.policy_simulation.baseline.simulated_stockout_units,
      },
      {
        policy: "SecondServe",
        leftovers: report.policy_simulation.secondserve.simulated_leftover_units,
        stockouts: report.policy_simulation.secondserve.simulated_stockout_units,
      },
    ];
  }, [report]);

  const improvement = report?.forecast_performance.mae_improvement_vs_baseline ?? null;
  const wasteChange = report?.policy_simulation.comparison.leftover_units_reduction_pct ?? null;
  const costChange = report?.policy_simulation.comparison.cost_exposure_reduction_pct ?? null;
  const actionRows = Object.entries(report?.surplus_outcomes.actions ?? {});
  const leftoverDelta = report?.policy_simulation.comparison.leftover_units_reduction ?? 0;

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand-lockup" href="/" aria-label="SecondServe overview">
          <div className="brand-mark"><Wheat size={21} strokeWidth={1.8} /></div>
          <div><div className="brand-name">secondserve<span>.</span></div><div className="brand-caption">BAKERY INTELLIGENCE</div></div>
        </a>
        <div className="workspace-switcher"><div className="workspace-avatar">DL</div><div className="workspace-copy"><strong>Daily Loaf Bakery</strong><span>Demo workspace</span></div><ChevronDown size={15} className="muted-icon" /></div>
        <div className="nav-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a className="nav-item" href="/"><Gauge size={17} />Overview</a>
          <a className="nav-item" href="/forecast"><TrendingUp size={17} />Demand forecast</a>
          <a className="nav-item" href="/production"><Package size={17} />Production planner</a>
          <a className="nav-item" href="/surplus"><Recycle size={17} />Surplus rescue</a>
          <a className="nav-item active" href="/performance"><BarChart3 size={17} />Performance</a>
        </nav>
        <div className="sidebar-bottom">
          <div className="impact-card"><div className="impact-icon"><Leaf size={17} /></div><strong>Make every batch count.</strong><p>Better forecasts. Smarter production. Less food waste.</p></div>
          <a className="nav-item" href="/data"><Database size={17} />Data &amp; imports</a>
          <a className="nav-item" href="https://www.nea.gov.sg/our-services/waste-management/waste-statistics-and-overall-recycling" target="_blank" rel="noreferrer"><CircleHelp size={17} />About food waste</a>
          <div className="profile-row"><div className="profile-avatar">D</div><div><strong>Demo operator</strong><span>Bakery manager</span></div><ChevronDown size={14} /></div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> <strong>Performance &amp; impact</strong></div>
          <div className="topbar-actions">
            <div className="connection-pill online"><span className="status-dot" />Analytics report</div>
            <button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button>
            <div className="date-chip"><CalendarDays size={15} /> Historical evaluation</div>
          </div>
        </header>

        <div className="content-wrap performance-wrap">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><Activity size={13} /> MEASURE WHAT THE MODEL DOES</div>
              <h1>Performance &amp; <span>impact.</span></h1>
              <p>Separate forecast accuracy, simulated operating outcomes and recorded surplus results.</p>
            </div>
            <div className="performance-actions">
              <label className="date-chip performance-select-label" htmlFor="test-days">Evaluation window</label>
              <select id="test-days" className="performance-select" value={testDays} onChange={(event) => setTestDays(Number(event.target.value))}>
                <option value={14}>Last 14 test days</option>
                <option value={28}>Last 28 test days</option>
                <option value={56}>Last 56 test days</option>
                <option value={90}>Last 90 test days</option>
              </select>
              <button className="secondary-button" onClick={() => void refresh(testDays)} disabled={busy}>
                {busy ? <LoaderCircle size={16} className="spin" /> : <RefreshCw size={15} />}
                Refresh
              </button>
            </div>
          </div>

          {error && <div className="alert error-alert"><Activity size={17} /><div><strong>Could not load analytics</strong><span>{error} Check that FastAPI is running on port 8000.</span></div></div>}
          {busy && !report && <div className="panel performance-loading"><LoaderCircle size={20} className="spin" /> Loading historical performance...</div>}

          {report && <>
            <div className="performance-period-note">
              <div><CheckCircle2 size={15} /><span>Evaluation period: <strong>{shortDate(report.evaluation_period.date_from)} – {shortDate(report.evaluation_period.date_to)}</strong></span></div>
              <span>Source: {report.data_source.replaceAll("_", " ")} · {report.evaluation_period.observations.toLocaleString("en-SG")} forecast observations</span>
            </div>

            <section className="metric-grid performance-metric-grid" aria-label="Performance metrics">
              <article className="metric-card">
                <div className="metric-top"><span>SecondServe forecast MAE</span><span className="metric-icon green"><Gauge size={17} /></span></div>
                <div className="metric-value">{report.forecast_performance.model_metrics.mae?.toFixed(2) ?? "—"}<small> units</small></div>
                <div className="metric-foot"><span className="metric-note">Lower is better</span><span className="metric-context">Rolling backtest</span></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Forecast WAPE</span><span className="metric-icon blue"><TrendingUp size={17} /></span></div>
                <div className="metric-value">{percent(report.forecast_performance.model_metrics.wape)}</div>
                <div className="metric-foot"><span className="metric-note">Absolute error / sales</span><span className="metric-context">Historical test set</span></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>MAE vs last-week baseline</span><span className="metric-icon violet"><BarChart3 size={17} /></span></div>
                <div className="metric-value">{signedPercent(improvement)}</div>
                <div className="metric-foot"><span className="metric-note">{improvement != null && improvement > 0 ? <ArrowDownRight size={13} /> : <ArrowUpRight size={13} />} {improvement != null && improvement > 0 ? "Lower error" : "Relative change"}</span><span className="metric-context">Backtested</span></div>
              </article>
              <article className="metric-card">
                <div className="metric-top"><span>Simulated leftover change</span><span className="metric-icon amber"><Recycle size={17} /></span></div>
                <div className="metric-value">{signedPercent(wasteChange)}</div>
                <div className="metric-foot"><span className="metric-note">{number(Math.abs(leftoverDelta))} units {leftoverDelta > 0 ? "fewer" : leftoverDelta < 0 ? "more" : "changed"}</span><span className="metric-context">Policy replay only</span></div>
              </article>
            </section>

            <section className="performance-chart-grid">
              <article className="panel">
                <div className="panel-header">
                  <div><div className="section-kicker">FORECAST EVALUATION</div><h2>Model accuracy comparison</h2><p>Rolling chronological backtest · lower MAE is better</p></div>
                  <div className="model-chip"><span /> {report.forecast_performance.model}</div>
                </div>
                <div className="chart-wrap performance-chart-wrap">
                  {forecastChart.some((row) => row.mae > 0) ? <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={forecastChart} margin={{ top: 12, right: 12, left: 0, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0e9" />
                      <XAxis dataKey="model" tick={{ fill: "#899386", fontSize: 10 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: "#9aa398", fontSize: 10 }} axisLine={false} tickLine={false} width={38} />
                      <Tooltip formatter={(value) => [`${Number(value ?? 0).toFixed(2)} units`, "MAE"] as [string, string]} />
                      <Bar dataKey="mae" name="Mean absolute error" fill="#4c8060" radius={[6, 6, 0, 0]} maxBarSize={72} />
                    </BarChart>
                  </ResponsiveContainer> : <div className="chart-empty">Not enough comparable historical observations.</div>}
                </div>
                <div className="chart-footnote"><span>SecondServe is compared with a last-week same-day benchmark.</span><span>{report.forecast_performance.model_metrics.observations} observations</span></div>
                {report.forecast_performance.selection_reason && (
                  <div className="performance-callout">
                    <strong>Automatic model selection</strong>
                    <span>{report.forecast_performance.selection_reason}</span>
                  </div>
                )}
              </article>

              <article className="panel">
                <div className="panel-header">
                  <div><div className="section-kicker">PRODUCTION POLICY REPLAY</div><h2>Simulated operational outcomes</h2><p>Historical replay · same realised demand</p></div>
                </div>
                <div className="chart-wrap performance-chart-wrap">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={policyChart} margin={{ top: 12, right: 12, left: 0, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0e9" />
                      <XAxis dataKey="policy" tick={{ fill: "#899386", fontSize: 9 }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fill: "#9aa398", fontSize: 10 }} axisLine={false} tickLine={false} width={38} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: 10, color: "#899386" }} />
                      <Bar dataKey="leftovers" name="Leftover units" fill="#d2a15b" radius={[5, 5, 0, 0]} />
                      <Bar dataKey="stockouts" name="Stockout units" fill="#7494ad" radius={[5, 5, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="chart-footnote"><span>Order-up-to policies are replayed against observed non-stockout sales.</span><span>{report.policy_simulation.secondserve.observations} rows</span></div>
              </article>
            </section>

            <section className="performance-detail-grid">
              <article className="panel">
                <div className="panel-header"><div><div className="section-kicker">SIMULATION SUMMARY</div><h2>Production policy comparison</h2><p>Estimated outcomes, not measured savings</p></div></div>
                <div className="performance-table-wrap">
                  <table className="performance-table">
                    <thead><tr><th>Metric</th><th>Last-week baseline</th><th>SecondServe</th></tr></thead>
                    <tbody>
                      <tr><td>Production units</td><td>{number(report.policy_simulation.baseline.simulated_production_units)}</td><td>{number(report.policy_simulation.secondserve.simulated_production_units)}</td></tr>
                      <tr><td>Potential leftover units</td><td>{number(report.policy_simulation.baseline.simulated_leftover_units)}</td><td>{number(report.policy_simulation.secondserve.simulated_leftover_units)}</td></tr>
                      <tr><td>Simulated stockout units</td><td>{number(report.policy_simulation.baseline.simulated_stockout_units)}</td><td>{number(report.policy_simulation.secondserve.simulated_stockout_units)}</td></tr>
                      <tr><td>Cost exposure proxy</td><td>{money(report.policy_simulation.baseline.simulated_cost_exposure)}</td><td>{money(report.policy_simulation.secondserve.simulated_cost_exposure)}</td></tr>
                    </tbody>
                  </table>
                </div>
                <div className="performance-callout"><strong>Cost exposure change: {signedPercent(costChange)}</strong><span>{money(report.policy_simulation.comparison.cost_exposure_reduction)} difference in the modelled overage and underage cost proxy.</span></div>
              </article>

              <article className="panel">
                <div className="panel-header"><div><div className="section-kicker">RECORDED OPERATIONS</div><h2>Historical waste records</h2><p>Values entered in your sales CSV</p></div><div className="round-icon"><Package size={17} /></div></div>
                <div className="recorded-impact-grid">
                  <div><span>Recorded discarded units</span><strong>{number(report.observed_operations.recorded_discarded_units)}</strong></div>
                  <div><span>Units sold</span><strong>{number(report.observed_operations.recorded_units_sold)}</strong></div>
                  <div><span>Units produced</span><strong>{number(report.observed_operations.recorded_units_produced)}</strong></div>
                  <div><span>Recorded discard share</span><strong>{percent(report.observed_operations.recorded_discard_rate)}</strong></div>
                </div>
                <div className="chart-footnote"><span>Discard data coverage</span><strong>{percent(report.observed_operations.discard_data_completeness)}</strong></div>
              </article>
            </section>

            <section className="performance-detail-grid">
              <article className="panel">
                <div className="panel-header"><div><div className="section-kicker">PRODUCT-LEVEL RESULTS</div><h2>Forecast performance by product</h2><p>MAE and WAPE on the held-out dates</p></div></div>
                <div className="performance-table-wrap">
                  <table className="performance-table">
                    <thead><tr><th>Product</th><th>MAE</th><th>WAPE</th><th>Bias</th><th>Rows</th></tr></thead>
                    <tbody>
                      {report.forecast_performance.per_product.map((row) => <tr key={row.product_name}>
                        <td>{row.product_name}</td><td>{row.mae?.toFixed(2) ?? "—"}</td><td>{percent(row.wape)}</td><td>{row.bias?.toFixed(2) ?? "—"}</td><td>{row.observations}</td>
                      </tr>)}
                    </tbody>
                  </table>
                </div>
              </article>

              <article className="panel">
                <div className="panel-header"><div><div className="section-kicker">SURPLUS RESCUE LOG</div><h2>Operator-recorded outcomes</h2><p>Saved surplus actions across all recorded dates</p></div><div className="round-icon"><Recycle size={17} /></div></div>
                <div className="recorded-impact-grid two-col">
                  <div><span>Rescued units</span><strong>{number(report.surplus_outcomes.recorded_recovered_units)}</strong></div>
                  <div><span>Discarded outcome units</span><strong>{number(report.surplus_outcomes.recorded_discarded_outcome_units)}</strong></div>
                  <div><span>Recorded surplus units</span><strong>{number(report.surplus_outcomes.recorded_surplus_units)}</strong></div>
                  <div><span>Rescue rate</span><strong>{report.surplus_outcomes.rescue_rate == null ? "—" : `${(report.surplus_outcomes.rescue_rate * 100).toFixed(1)}%`}</strong></div>
                </div>
                {actionRows.length > 0 ? <div className="action-breakdown">
                  {actionRows.map(([action, values]) => <div key={action}><span>{action.replaceAll("_", " ")}</span><strong>{values.events} events · {values.units} units</strong></div>)}
                </div> : <div className="chart-empty performance-empty-small">No operator outcome events have been recorded yet.</div>}
                <div className="chart-footnote"><span>{report.surplus_outcomes.evidence_label}</span></div>
              </article>
            </section>

            <article className="panel methodology-panel">
              <div className="panel-header"><div><div className="section-kicker">HOW TO INTERPRET THIS PAGE</div><h2>Methodology &amp; evidence labels</h2><p>What the reported numbers do—and do not—mean</p></div></div>
              <div className="methodology-list">
                {report.methodology.map((item, index) => <div key={index}><span>{index + 1}</span><p>{item}</p></div>)}
              </div>
              <div className="performance-warning"><Activity size={16} /><p>{report.disclaimer}</p></div>
              <div className="performance-source-line">Generated {new Date(report.generated_at).toLocaleString("en-SG")} · {report.policy_simulation.skipped_rows} simulation rows skipped · {report.policy_simulation.opening_stock_imputed_zero_rows} missing opening-stock values assumed zero.</div>
            </article>
          </>}
        </div>
      </section>
    </main>
  );
}

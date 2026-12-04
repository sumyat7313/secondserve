"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, ArrowDownRight, BarChart3, Bell, CalendarDays, CheckCircle2,
  ChevronDown, CircleHelp, Clock3, Database, Gauge, HandHeart, Leaf,
  LoaderCircle, Package, RefreshCw, Recycle, TrendingUp, Wheat,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import { analyzeSurplus, getForecast, getSurplusEvents, recordSurplusOutcome } from "@/lib/api";
import type {
  ForecastResponse, SurplusAction, SurplusAnalysisProduct, SurplusAnalysisResponse,
  SurplusInventoryInput, SurplusOutcomeEvent,
} from "@/types";

type InventoryDraft = { stock: string; sold: string; discount: string };

function fmt(value: number | null | undefined, digits = 0) {
  if (value == null || !Number.isFinite(value)) return "—";
  return value.toLocaleString("en-SG", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function money(value: number | null | undefined) {
  return value == null ? "—" : `$${value.toFixed(2)}`;
}

function shortDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-SG", {
    day: "numeric", month: "short", year: "numeric",
  });
}

function actionLabel(value: SurplusAction) {
  const labels: Record<SurplusAction, string> = {
    markdown: "Markdown",
    redistribution: "Redistribution",
    staff_meal: "Staff meal",
    discarded: "Discarded",
    none: "No action",
  };
  return labels[value];
}

function statusLabel(row: SurplusAnalysisProduct) {
  if (row.status === "needs_inventory") return "Enter stock";
  if (row.status === "action_recommended") return "Review surplus";
  if (row.status === "stockout_risk") return "Stockout risk";
  return "Balanced";
}

export default function SurplusRescuePage() {
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [analysis, setAnalysis] = useState<SurplusAnalysisResponse | null>(null);
  const [events, setEvents] = useState<SurplusOutcomeEvent[]>([]);
  const [eventStorage, setEventStorage] = useState("");
  const [inventoryDrafts, setInventoryDrafts] = useState<Record<string, InventoryDraft>>({});
  const [analysisDate, setAnalysisDate] = useState("");
  const [hoursElapsed, setHoursElapsed] = useState("6");
  const [operatingHours, setOperatingHours] = useState("10");
  const [busy, setBusy] = useState(false);
  const [recordBusy, setRecordBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedProduct, setSelectedProduct] = useState("");
  const [outcomeAction, setOutcomeAction] = useState<SurplusAction>("markdown");
  const [outcomeUnits, setOutcomeUnits] = useState("0");
  const [outcomeNotes, setOutcomeNotes] = useState("");
  const [discountPercent, setDiscountPercent] = useState("15");

  const loadInitial = useCallback(async () => {
    setBusy(true);
    setAnalysis(null);
    setError("");
    try {
      const [forecastData, eventData] = await Promise.all([getForecast(14), getSurplusEvents(50)]);
      setForecast(forecastData);
      setEvents(eventData.events);
      setEventStorage(eventData.storage);
      const firstDate = forecastData.forecasts[0]?.date ?? "";
      setAnalysisDate(firstDate);
      const names = Array.from(new Set(forecastData.forecasts
        .filter((row) => row.date === firstDate)
        .map((row) => row.product_name)));
      setInventoryDrafts(Object.fromEntries(names.map((name) => [name, { stock: "", sold: "", discount: "" }])));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load forecast and surplus history.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => { void loadInitial(); }, [loadInitial]);

  const dates = useMemo(() => Array.from(new Set((forecast?.forecasts ?? []).map((row) => row.date))), [forecast]);
  const dateForecasts = useMemo(
    () => (forecast?.forecasts ?? []).filter((row) => row.date === analysisDate),
    [forecast, analysisDate],
  );

  function updateDraft(productName: string, field: keyof InventoryDraft, value: string) {
    setInventoryDrafts((previous) => ({
      ...previous,
      [productName]: { ...(previous[productName] ?? { stock: "", sold: "", discount: "15" }), [field]: value },
    }));
  }

  function changeDate(value: string) {
    setAnalysisDate(value);
    setAnalysis(null);
    setNotice("");
    const names = Array.from(new Set((forecast?.forecasts ?? [])
      .filter((row) => row.date === value)
      .map((row) => row.product_name)));
    setInventoryDrafts(Object.fromEntries(names.map((name) => [name, { stock: "", sold: "", discount: "" }])));
  }

  async function runAnalysis() {
    setError("");
    setNotice("");
    const elapsed = Number(hoursElapsed);
    const totalHours = Number(operatingHours);
    if (!Number.isFinite(elapsed) || !Number.isFinite(totalHours) || totalHours <= 0 || elapsed < 0 || elapsed > totalHours) {
      setError("Enter valid trading hours. Hours elapsed must be between zero and operating hours.");
      return;
    }
    const defaultDiscount = Number(discountPercent);
    if (!Number.isFinite(defaultDiscount) || defaultDiscount < 0 || defaultDiscount > 80) {
      setError("Default markdown discount must be between 0% and 80%.");
      return;
    }
    let invalidProduct = "";
    const inventory: SurplusInventoryInput[] = dateForecasts.flatMap((row) => {
      const draft = inventoryDrafts[row.product_name];
      if (!draft || draft.stock.trim() === "") return [];
      const stock = Number(draft.stock);
      const sold = draft.sold.trim() === "" ? null : Number(draft.sold);
      const discount = Number(draft.discount.trim() === "" ? discountPercent : draft.discount);
      if (!Number.isInteger(stock) || stock < 0 || (sold !== null && (!Number.isInteger(sold) || sold < 0)) || !Number.isFinite(discount) || discount < 0 || discount > 80) {
        invalidProduct = row.product_name;
        return [];
      }
      return [{
        product_name: row.product_name,
        current_stock: stock,
        units_sold_today: sold,
        markdown_discount_pct: discount,
      }];
    });
    if (invalidProduct) {
      setError(`Check the stock, units sold and markdown discount entered for ${invalidProduct}. Quantities must be whole numbers and discount must be 0–80%.`);
      return;
    }
    if (inventory.length === 0) {
      setError("Enter a non-negative physical stock count for at least one product before analysing surplus.");
      return;
    }
    setBusy(true);
    try {
      const result = await analyzeSurplus({
        analysis_date: analysisDate,
        hours_elapsed: elapsed,
        operating_hours: totalHours,
        inventory,
      });
      setAnalysis(result);
      const firstActionable = result.products.find((row) => row.projected_surplus_units != null && row.projected_surplus_units > 0);
      if (firstActionable) {
        setSelectedProduct(firstActionable.product_name);
        setOutcomeUnits(String(firstActionable.projected_surplus_units ?? 0));
      } else {
        setSelectedProduct("");
        setOutcomeUnits("0");
      }
      const saved = result.inventory_snapshots_saved;
      const snap = result.inventory_snapshot_warning
        ? ` Snapshot warning: ${result.inventory_snapshot_warning}`
        : typeof saved === "number" && saved > 0
          ? ` Inventory snapshots saved: ${saved}.`
          : " Inventory snapshots were not stored because no database is connected. The projection is still valid.";
      setNotice(`Analysed ${result.analysed_products} product stock count(s) for ${shortDate(result.analysis_date)}.${snap}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not analyse potential surplus.");
    } finally {
      setBusy(false);
    }
  }

  const selectedResult = analysis?.products.find((row) => row.product_name === selectedProduct) ?? null;
  const chartData = useMemo(() => (analysis?.products ?? [])
    .filter((row) => (row.projected_surplus_units ?? 0) > 0)
    .sort((a, b) => (b.projected_surplus_units ?? 0) - (a.projected_surplus_units ?? 0))
    .map((row) => ({
      product: row.product_name.length > 16 ? `${row.product_name.slice(0, 14)}…` : row.product_name,
      surplus: row.projected_surplus_units ?? 0,
    })), [analysis]);

  async function submitOutcome() {
    if (!analysis || !selectedResult || selectedResult.projected_surplus_units == null) return;
    const units = Number(outcomeUnits);
    if (!Number.isInteger(units) || units < 0) {
      setError("Outcome units must be a whole number of zero or more. The projection is an estimate, so the actual quantity can be higher.");
      return;
    }
    if (outcomeAction === "none" && units !== 0) {
      setError("Use zero outcome units when recording no action.");
      return;
    }
    setRecordBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await recordSurplusOutcome({
        event_date: analysis.analysis_date,
        product_name: selectedResult.product_name,
        projected_surplus_units: selectedResult.projected_surplus_units,
        action_taken: outcomeAction,
        outcome_units: units,
        notes: outcomeNotes.trim() || undefined,
      });
      setEvents((previous) => [result.event, ...previous].slice(0, 50));
      if (result.storage) setEventStorage(result.storage);
      const where = result.storage ? ` Saved via ${result.storage}.` : "";
      const warn = result.warning ? ` ${result.warning}` : "";
      setNotice(`Recorded ${actionLabel(outcomeAction).toLowerCase()} outcome for ${selectedResult.product_name}.${where}${warn}`);
      setOutcomeNotes("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the surplus outcome.");
    } finally {
      setRecordBusy(false);
    }
  }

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
          <a className="nav-item active" href="/surplus"><Recycle size={17} />Surplus rescue</a>
          <a className="nav-item" href="/performance"><BarChart3 size={17} />Performance</a>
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
          <div className="breadcrumb"><a href="/">Workspace</a><span>/</span><strong>Surplus rescue</strong></div>
          <div className="topbar-actions"><div className="connection-pill online"><span className="status-dot" />API data</div><button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button><div className="date-chip"><CalendarDays size={15} /> Surplus workspace</div></div>
        </header>

        <div className="content-wrap">
          <div className="page-heading">
            <div><div className="eyebrow"><Recycle size={13} /> SURPLUS INTELLIGENCE</div><h1>Surplus rescue<span>.</span></h1><p>Spot potential leftovers early and record what happened to them.</p></div>
            <button className="secondary-button" onClick={() => void loadInitial()} disabled={busy}>{busy ? <LoaderCircle size={16} className="spin" /> : <RefreshCw size={15} />} Refresh data</button>
          </div>

          {error && <div className="alert error-alert"><AlertTriangle size={17} /><div><strong>Could not complete surplus workflow</strong><span>{error}</span></div></div>}
          {notice && <div className="production-notice"><CheckCircle2 size={16} />{notice}</div>}

          <section className="surplus-assumptions panel">
            <div className="panel-header"><div><div className="section-kicker">ANALYSIS SETUP</div><h2>Current trading snapshot</h2><p>Enter what is physically on hand now. Daily sales forecasts are spread across the operating hours.</p></div><div className="round-icon rescue"><Clock3 size={17} /></div></div>
            <div className="surplus-control-grid">
              <label className="field-label">Analysis date
                <select value={analysisDate} onChange={(event) => changeDate(event.target.value)} disabled={!dates.length}>
                  {dates.map((value) => <option key={value} value={value}>{shortDate(value)}</option>)}
                </select>
              </label>
              <label className="field-label">Hours elapsed
                <input type="number" min="0" max="24" step="0.5" value={hoursElapsed} onChange={(event) => setHoursElapsed(event.target.value)} />
              </label>
              <label className="field-label">Total operating hours
                <input type="number" min="1" max="24" step="0.5" value={operatingHours} onChange={(event) => setOperatingHours(event.target.value)} />
              </label>
              <label className="field-label">Default markdown discount
                <div className="surplus-percent-input"><input type="number" min="0" max="80" step="1" value={discountPercent} onChange={(event) => setDiscountPercent(event.target.value)} /><span>%</span></div>
              </label>
            </div>
            <div className="surplus-guidance"><AlertTriangle size={15} /><span>Selected analysis date: <strong>{analysisDate ? shortDate(analysisDate) : "not loaded"}</strong>. This is a forecast day, not necessarily today. Enter the physical count still on hand, and units sold so far on that selected date. Sales are assumed to spread evenly across trading hours because hourly POS history is not available. Food safety is not decided by this app.</span></div>
          </section>

          <section className="panel surplus-input-panel">
            <div className="panel-header"><div><div className="section-kicker">PHYSICAL INVENTORY</div><h2>Enter current stock by product</h2><p>Units sold so far on the selected date is optional. It adjusts the remaining-demand estimate.</p></div><div className="round-icon"><Package size={17} /></div></div>
            <div className="table-scroll"><table className="data-table surplus-table">
              <thead><tr><th>PRODUCT</th><th>FULL-DAY FORECAST</th><th>CURRENT STOCK</th><th>SOLD SO FAR ON SELECTED DATE</th><th>MARKDOWN</th></tr></thead>
              <tbody>{dateForecasts.map((row) => {
                const draft = inventoryDrafts[row.product_name] ?? { stock: "", sold: "", discount: discountPercent };
                return <tr key={row.product_name}>
                  <td><div className="product-cell"><span className="product-dot"><Wheat size={14} /></span><strong>{row.product_name}</strong></div></td>
                  <td><strong>{fmt(row.predicted_demand, 1)} units</strong><span className="production-range">Range {fmt(row.lower_bound)}–{fmt(row.upper_bound)}</span></td>
                  <td><label className="production-input-label"><span className="sr-only">Current stock for {row.product_name}</span><input aria-label={`Current stock for ${row.product_name}`} type="number" min="0" step="1" placeholder="Count" value={draft.stock} onChange={(event) => updateDraft(row.product_name, "stock", event.target.value)} /></label><span className="production-range">Physical count now</span></td>
                  <td><label className="production-input-label"><span className="sr-only">Units sold so far on the selected date for {row.product_name}</span><input aria-label={`Units sold so far on the selected date for ${row.product_name}`} type="number" min="0" step="1" placeholder="Optional" value={draft.sold} onChange={(event) => updateDraft(row.product_name, "sold", event.target.value)} /></label><span className="production-range">On {analysisDate ? shortDate(analysisDate) : "selected date"}</span></td>
                  <td><label className="production-input-label"><span className="sr-only">Markdown discount for {row.product_name}</span><input aria-label={`Markdown discount for ${row.product_name}`} type="number" min="0" max="80" step="1" value={draft.discount || discountPercent} onChange={(event) => updateDraft(row.product_name, "discount", event.target.value)} /><span>%</span></label><span className="production-range">Suggested price only</span></td>
                </tr>;
              })}</tbody>
            </table></div>
            {dateForecasts.length === 0 && <div className="surplus-empty">No forecast rows are available for this date. Refresh the forecast data or choose another date.</div>}
            <div className="production-actions"><div className="production-footnote"><Clock3 size={14} /> Forecast data through {forecast ? shortDate(forecast.last_observed_date) : "—"}</div><button className="primary-button" onClick={() => void runAnalysis()} disabled={busy || dateForecasts.length === 0}>{busy ? <LoaderCircle size={15} className="spin" /> : <Recycle size={15} />} Analyse potential surplus</button></div>
          </section>

          {analysis && <>
            <section className="metric-grid production-metrics" aria-label="Surplus summary">
              <article className="metric-card feature-metric"><div className="metric-top"><span>Projected surplus</span><span className="metric-icon amber"><Recycle size={17} /></span></div><div className="metric-value">{fmt(analysis.total_projected_surplus_units)}<small> units</small></div><div className="metric-foot"><span className="metric-note"><CalendarDays size={13} /> {shortDate(analysis.analysis_date)}</span><span className="metric-context">Estimated at closing</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Products with surplus</span><span className="metric-icon amber"><AlertTriangle size={17} /></span></div><div className="metric-value">{analysis.products_with_surplus}<small> SKUs</small></div><div className="metric-foot"><span className="metric-note">Review suggested</span><span className="metric-context">Not an automatic action</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Stockout risk</span><span className="metric-icon blue"><ArrowDownRight size={17} /></span></div><div className="metric-value">{analysis.products_at_stockout_risk}<small> SKUs</small></div><div className="metric-foot"><span className="metric-note">Potential demand shortfall</span><span className="metric-context">Check availability</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Inventory still needed</span><span className="metric-icon purple"><Package size={17} /></span></div><div className="metric-value">{analysis.products_needing_inventory}<small> SKUs</small></div><div className="metric-foot"><span className="metric-note">No physical count entered</span><span className="metric-context">Complete stock inputs</span></div></article>
            </section>

            <section className="panel surplus-results-panel">
              <div className="panel-header"><div><div className="section-kicker">FORECAST-LED STOCK PROJECTION</div><h2>Products to review</h2><p>Potential surplus is current stock less estimated remaining sales, rounded conservatively.</p></div><div className="model-chip"><span /> {analysis.model.replaceAll("_", " ")}</div></div>
              <div className="table-scroll"><table className="data-table surplus-table results-table">
                <thead><tr><th>PRODUCT</th><th>CURRENT STOCK</th><th>REMAINING SALES</th><th>PROJECTED SURPLUS</th><th>MARKDOWN PRICE</th><th>STATUS</th><th>OUTCOME</th></tr></thead>
                <tbody>{analysis.products.map((row) => <tr key={row.product_name}>
                  <td><div className="product-cell"><span className="product-dot"><Wheat size={14} /></span><strong>{row.product_name}</strong></div></td>
                  <td>{fmt(row.current_stock)} units</td>
                  <td>{fmt(row.expected_remaining_sales, 1)} units{row.pace_factor_applied && <span className="production-range">Pace ×{fmt(row.pace_factor, 2)}</span>}</td>
                  <td><span className={row.projected_surplus_units && row.projected_surplus_units > 0 ? "surplus-qty" : "production-quantity"}>{fmt(row.projected_surplus_units)} <small>units</small></span></td>
                  <td>{money(row.suggested_markdown_price)}{row.suggested_markdown_price != null && <span className="production-range">{fmt(row.markdown_discount_pct)}% off historical median</span>}</td>
                  <td><span className={`production-status ${row.status}`}>{statusLabel(row)}</span></td>
                  <td>{row.projected_surplus_units != null && row.projected_surplus_units > 0 ? <button className="text-button" onClick={() => { setSelectedProduct(row.product_name); setOutcomeUnits(String(row.projected_surplus_units)); }}>Record outcome →</button> : <span className="history-cell">—</span>}</td>
                </tr>)}</tbody>
              </table></div>
            </section>

            <section className="surplus-lower-grid">
              <article className="panel surplus-chart-panel"><div className="panel-header"><div><div className="section-kicker">POTENTIAL LEFTOVERS</div><h2>Projected surplus by product</h2><p>Only products with a positive surplus estimate are shown.</p></div><div className="round-icon rescue"><BarChart3 size={17} /></div></div><div className="surplus-chart">{chartData.length ? <ResponsiveContainer width="100%" height="100%"><BarChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 38 }}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf1e9"/><XAxis dataKey="product" angle={-22} textAnchor="end" interval={0} tick={{ fill: "#899487", fontSize: 9 }}/><YAxis allowDecimals={false} tick={{ fill: "#899487", fontSize: 9 }}/><Tooltip/><Bar dataKey="surplus" name="Projected surplus units" fill="#b98a4b" radius={[4, 4, 0, 0]}/></BarChart></ResponsiveContainer> : <div className="chart-empty">No positive projected surplus for this date. Products may be balanced or at stockout risk.</div>}</div></article>

              <article className="panel surplus-outcome-panel"><div className="panel-header"><div><div className="section-kicker">CLOSE THE LOOP</div><h2>Record what happened</h2><p>Actual outcomes create a history for later impact reporting.</p></div><div className="round-icon"><CheckCircle2 size={17} /></div></div>
                <div className="surplus-outcome-form">
                  <label className="field-label">Product
                    <select value={selectedProduct} onChange={(event) => { setSelectedProduct(event.target.value); const picked = analysis.products.find((row) => row.product_name === event.target.value); setOutcomeUnits(String(picked?.projected_surplus_units ?? 0)); }}>
                      {analysis.products.filter((row) => row.projected_surplus_units != null).length === 0
                        ? <option value="">Enter a stock count before recording</option>
                        : analysis.products.filter((row) => row.projected_surplus_units != null).map((row) => <option key={row.product_name} value={row.product_name}>{row.product_name}</option>)}
                    </select>
                  </label>
                  <label className="field-label">Action taken
                    <select value={outcomeAction} onChange={(event) => { const action = event.target.value as SurplusAction; setOutcomeAction(action); if (action === "none") setOutcomeUnits("0"); }}>
                      <option value="markdown">Markdown sale</option><option value="redistribution">Redistribution</option><option value="staff_meal">Staff meal</option><option value="discarded">Discarded</option><option value="none">No action</option>
                    </select>
                  </label>
                  <label className="field-label">Units handled
                    <input type="number" min="0" step="1" disabled={outcomeAction === "none"} value={outcomeUnits} onChange={(event) => setOutcomeUnits(event.target.value)} />
                  </label>
                  <label className="field-label">Notes (optional)
                    <textarea rows={2} maxLength={500} placeholder="e.g. markdown offered from 5 PM" value={outcomeNotes} onChange={(event) => setOutcomeNotes(event.target.value)} />
                  </label>
                  <div className="surplus-human-check"><HandHeart size={15}/><span>Redistribution requires a separate human check of food safety, handling, shelf life and recipient suitability.</span></div>
                  <button className="primary-button" onClick={() => void submitOutcome()} disabled={recordBusy || !selectedResult || selectedResult.projected_surplus_units == null}>{recordBusy ? <LoaderCircle size={15} className="spin" /> : <CheckCircle2 size={15}/>} Save outcome</button>
                </div>
              </article>
            </section>

            <section className="panel surplus-method-panel"><div className="panel-header"><div><div className="section-kicker">HOW THIS ESTIMATE WORKS</div><h2>Transparent assumptions</h2><p>This is a practical first version, not a live hourly demand model.</p></div><div className="round-icon"><Gauge size={17}/></div></div><div className="surplus-assumption-list">{analysis.assumptions.map((item, index) => <div key={index}><CheckCircle2 size={14}/><span>{item}</span></div>)}</div><div className="production-disclaimer"><AlertTriangle size={15}/>{analysis.disclaimer}</div></section>
          </>}

          <section className="panel surplus-events-panel"><div className="panel-header"><div><div className="section-kicker">OUTCOME HISTORY</div><h2>Recorded surplus actions</h2><p>{eventStorage ? `Latest storage mode: ${eventStorage}.` : "History loads with the page, before a new analysis."} Synthetic demo data is not a real bakery record.</p></div><div className="round-icon"><Database size={17}/></div></div>
            <div className="table-scroll"><table className="data-table surplus-table"><thead><tr><th>RECORDED</th><th>PRODUCT</th><th>ACTION</th><th>PROJECTED SURPLUS</th><th>UNITS HANDLED</th><th>NOTES</th></tr></thead><tbody>
              {events.length ? events.map((event) => <tr key={event.event_id}><td>{shortDate(event.event_date)}</td><td><strong>{event.product_name}</strong></td><td>{actionLabel(event.action_taken)}</td><td>{fmt(event.projected_surplus_units)}</td><td>{fmt(event.outcome_units)}</td><td className="surplus-note-cell">{event.notes || "—"}</td></tr>) : <tr><td colSpan={6} className="empty-row">{busy && !forecast ? "Loading recorded outcomes…" : "No surplus outcomes recorded yet."}</td></tr>}
            </tbody></table></div>
          </section>

          {busy && !forecast && !error && <div className="panel production-loading"><LoaderCircle size={20} className="spin"/>Loading demand forecasts and recorded outcomes…</div>}
          <footer className="page-footer"><span>SECONDServe <b>·</b> Turn surplus signals into responsible action.</span><span>All markdown and redistribution decisions require operator approval.</span></footer>
        </div>
      </section>
    </main>
  );
}

"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, ArrowDown, BarChart3, Bell, CalendarDays, CheckCircle2,
  ChevronDown, CircleHelp, Clock3, Database, Gauge, Leaf, LoaderCircle,
  Package, RefreshCw, Recycle, ShoppingBasket, TrendingUp, Wheat,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import { getProductionPlan } from "@/lib/api";
import type { ProductionInventoryInput, ProductionPlanProduct, ProductionPlanResponse } from "@/types";

function money(value: number | null | undefined) {
  return value == null ? "—" : `$${value.toFixed(2)}`;
}

function number(value: number | null | undefined, digits = 0) {
  return value == null ? "—" : value.toLocaleString("en-SG", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function shortDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-SG", {
    day: "numeric", month: "short", year: "numeric",
  });
}

function statusLabel(row: ProductionPlanProduct) {
  if (row.status === "ready") return "Ready to review";
  if (row.status === "verify_inventory") return "Verify stock";
  if (row.status === "needs_cost_data") return "Missing prices / costs";
  if (row.status === "check_unit_economics") return "Check unit economics";
  return "Check salvage value";
}

export default function ProductionPlannerPage() {
  const [plan, setPlan] = useState<ProductionPlanResponse | null>(null);
  const [inventoryInputs, setInventoryInputs] = useState<Record<string, string>>({});
  const [salvageInputs, setSalvageInputs] = useState<Record<string, string>>({});
  const [confirmedProducts, setConfirmedProducts] = useState<Record<string, true>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lastUpdated, setLastUpdated] = useState("");

  const loadPlan = useCallback(async (overrides?: ProductionInventoryInput[]) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await getProductionPlan(overrides ?? []);
      setPlan(result);
      setInventoryInputs((previous) => {
        const next = { ...previous };
        result.products.forEach((row) => {
          if (next[row.product_name] === undefined) next[row.product_name] = String(row.usable_inventory ?? 0);
        });
        return next;
      });
      setSalvageInputs((previous) => {
        const next = { ...previous };
        result.products.forEach((row) => {
          if (next[row.product_name] === undefined) next[row.product_name] = String(row.salvage_value ?? 0);
        });
        return next;
      });
      setLastUpdated(new Date().toLocaleTimeString("en-SG", { hour: "2-digit", minute: "2-digit" }));
      if (overrides) setNotice("Recommendations recalculated using the inventory values you entered.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate the production plan.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => { void loadPlan(); }, [loadPlan]);

  const chartData = useMemo(() => (plan?.products ?? [])
    .filter((row) => row.recommended_units !== null)
    .map((row) => ({
      product: row.product_name.length > 17 ? `${row.product_name.slice(0, 15)}…` : row.product_name,
      demand: Number(row.predicted_demand.toFixed(1)),
      prepare: row.recommended_units ?? 0,
    })), [plan]);

  const readyCount = plan?.products.filter((row) => row.status === "ready").length ?? 0;
  const verifyCount = plan?.products.filter((row) => row.status === "verify_inventory").length ?? 0;
  const unplannableCount = plan ? plan.total_products - plan.plannable_products : 0;

  function markConfirmed(productName: string) {
    setConfirmedProducts((previous) => (
      previous[productName] ? previous : { ...previous, [productName]: true }
    ));
  }

  function recalculate() {
    if (!plan) return;
    const overrides: ProductionInventoryInput[] = plan.products
      .filter((row) => confirmedProducts[row.product_name])
      .map((row) => ({
        product_name: row.product_name,
        usable_inventory: Math.max(0, Math.floor(Number(inventoryInputs[row.product_name] ?? row.usable_inventory) || 0)),
        salvage_value: Math.max(0, Number(salvageInputs[row.product_name] ?? row.salvage_value) || 0),
      }));
    if (overrides.length === 0) {
      setError("Edit at least one product's stock or salvage value. Unedited products stay as estimates and are not marked ready.");
      return;
    }
    void loadPlan(overrides);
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
          <a className="nav-item active" href="/production"><ShoppingBasket size={17} />Production planner</a>
          <a className="nav-item" href="/surplus"><Recycle size={17} />Surplus rescue</a>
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
          <div className="breadcrumb"><a href="/">Workspace</a><span>/</span><strong>Production planner</strong></div>
          <div className="topbar-actions"><div className="connection-pill online"><span className="status-dot" />API data</div><button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button><div className="date-chip"><CalendarDays size={15} /> Production workspace</div></div>
        </header>

        <div className="content-wrap">
          <div className="page-heading">
            <div><div className="eyebrow"><ShoppingBasket size={13} /> PRODUCTION INTELLIGENCE</div><h1>Production planner<span>.</span></h1><p>Turn your demand forecast into an inventory-aware preparation plan.</p></div>
            <button className="secondary-button" onClick={() => void loadPlan()} disabled={busy}>{busy ? <LoaderCircle size={16} className="spin" /> : <RefreshCw size={15} />} Refresh plan</button>
          </div>

          {error && <div className="alert error-alert"><AlertTriangle size={17} /><div><strong>Could not generate production plan</strong><span>{error} Check that the FastAPI server is running on port 8000.</span></div></div>}
          {notice && <div className="production-notice"><CheckCircle2 size={16} />{notice}</div>}

          {plan && <>
            <section className="metric-grid production-metrics" aria-label="Production summary">
              <article className="metric-card feature-metric"><div className="metric-top"><span>Recommended preparation</span><span className="metric-icon green"><ShoppingBasket size={17} /></span></div><div className="metric-value">{number(plan.total_recommended_units)}<small> units</small></div><div className="metric-foot"><span className="metric-note"><CalendarDays size={13} /> {shortDate(plan.production_date)}</span><span className="metric-context">All plannable products</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Products ready to review</span><span className="metric-icon blue"><CheckCircle2 size={17} /></span></div><div className="metric-value">{readyCount}<small> / {plan.total_products}</small></div><div className="metric-foot"><span className="metric-note">Operator inventory entered</span><span className="metric-context">Manual confirmation</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Inventory checks needed</span><span className="metric-icon amber"><Package size={17} /></span></div><div className="metric-value">{verifyCount}<small> products</small></div><div className="metric-foot"><span className="metric-note">Verify physical stock</span><span className="metric-context">Before accepting</span></div></article>
              <article className="metric-card"><div className="metric-top"><span>Products needing cost data</span><span className="metric-icon purple"><Gauge size={17} /></span></div><div className="metric-value">{unplannableCount}<small> products</small></div><div className="metric-foot"><span className="metric-note">Check imported CSV</span><span className="metric-context">Price and cost required</span></div></article>
            </section>

            {plan.inventory_confirmation_required && <div className="production-warning"><AlertTriangle size={17} /><div><strong>Verify estimated inventory before accepting this plan.</strong><span>Some starting stock values were inferred from the latest recorded sales row. Enter a current physical count below to mark each product as ready for review.</span></div></div>}

            <section className="panel production-table-panel">
              <div className="panel-header"><div><div className="section-kicker">NEWSVENDOR MODEL · INVENTORY-AWARE</div><h2>Next production day&apos;s preparation plan</h2><p>Recommendations use forecast demand, unit economics and the stock quantity you enter.</p></div><div className="model-chip"><span /> Newsvendor optimisation</div></div>
              <div className="table-scroll"><table className="data-table production-table">
                <thead><tr><th>PRODUCT</th><th>DEMAND FORECAST</th><th>USABLE STOCK</th><th>SALVAGE VALUE / UNIT</th><th>TARGET STOCK</th><th>PREPARE</th><th>STATUS</th></tr></thead>
                <tbody>{plan.products.map((row) => <tr key={row.product_name}>
                  <td><div className="product-cell"><span className="product-dot"><Wheat size={14} /></span><strong>{row.product_name}</strong></div><span className="production-economics">Sell {money(row.selling_price)} · Cost {money(row.production_cost)}</span></td>
                  <td><strong>{number(row.predicted_demand, 1)} units</strong><span className="production-range">Range {number(row.lower_bound)}–{number(row.upper_bound)}</span></td>
                  <td><label className="production-input-label"><span className="sr-only">Usable inventory for {row.product_name}</span><input type="number" min="0" step="1" value={inventoryInputs[row.product_name] ?? String(row.usable_inventory)} onChange={(event) => { markConfirmed(row.product_name); setInventoryInputs((previous) => ({ ...previous, [row.product_name]: event.target.value })); }} /></label><span className="production-range">{row.inventory_source === "operator_entered" ? "Operator entered" : "Starting estimate · verify"}</span></td>
                  <td><label className="production-input-label"><span className="sr-only">Salvage value for {row.product_name}</span><span>$</span><input type="number" min="0" step="0.05" value={salvageInputs[row.product_name] ?? String(row.salvage_value)} onChange={(event) => { markConfirmed(row.product_name); setSalvageInputs((previous) => ({ ...previous, [row.product_name]: event.target.value })); }} /></label><span className="production-range">Per unsold unit</span></td>
                  <td><strong>{number(row.target_stock)} units</strong><span className="production-range">{row.critical_ratio == null ? "—" : `Target quantile ${Math.round(row.critical_ratio * 100)}%`}</span></td>
                  <td><span className="production-quantity">{number(row.recommended_units)} <small>units</small></span></td>
                  <td><span className={`production-status ${row.status}`}>{statusLabel(row)}</span></td>
                </tr>)}</tbody>
              </table></div>
              <div className="production-actions"><div className="production-footnote"><Clock3 size={14} /> Forecast based on sales through {shortDate(plan.last_observed_date)} · Updated {lastUpdated || "—"}{plan.persistence?.storage === "not_persisted" ? " · This plan was not saved to a database." : ""}{plan.persistence?.warning ? ` · ${plan.persistence.warning}` : ""}</div><button className="primary-button" onClick={recalculate} disabled={busy}>{busy ? <LoaderCircle size={15} className="spin" /> : <RefreshCw size={15} />} Apply inventory &amp; recalculate</button></div>
            </section>

            <section className="production-bottom-grid">
              <article className="panel production-chart-panel"><div className="production-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={chartData}
                  margin={{
                    top: 8,
                    right: 12,
                    left: -15,
                    bottom: 55,
                  }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke="#edf1e9"
                  />

                  <XAxis
                    dataKey="product"
                    angle={-25}
                    textAnchor="end"
                    interval={0}
                    height={65}
                    tick={{ fill: "#899487", fontSize: 9 }}
                  />

                  <YAxis
                    tick={{ fill: "#899487", fontSize: 9 }}
                  />

                  <Tooltip />

                  <Legend
                    verticalAlign="top"
                    align="center"
                    height={32}
                    wrapperStyle={{
                      fontSize: 10,
                      paddingBottom: 8,
                    }}
                  />

                  <Bar
                    dataKey="demand"
                    name="Predicted demand"
                    fill="#aac2a7"
                    radius={[4, 4, 0, 0]}
                  />

                  <Bar
                    dataKey="prepare"
                    name="Additional preparation"
                    fill="#477d5c"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div></article>
              <article className="panel production-method-panel"><div className="panel-header"><div><div className="section-kicker">HOW THE ENGINE DECIDES</div><h2>Optimisation logic</h2><p>Business economics determine the target demand quantile.</p></div><div className="round-icon"><Gauge size={17} /></div></div><div className="production-formula"><span>Critical ratio</span><strong>Underage cost ÷ (Underage + Overage)</strong></div><div className="production-method-list"><div><CheckCircle2 size={15}/><span><strong>Underage cost</strong> — lost contribution margin when customer demand cannot be served.</span></div><div><CheckCircle2 size={15}/><span><strong>Overage cost</strong> — production cost less the recovery value of unsold stock.</span></div><div><CheckCircle2 size={15}/><span><strong>Demand uncertainty</strong> — estimated from chronological backtest errors, with a documented fallback.</span></div><div><ArrowDown size={15}/><span><strong>Preparation</strong> — target stock minus usable inventory, never below zero.</span></div></div></article>
            </section>
            <div className="production-disclaimer"><AlertTriangle size={15}/>{plan.disclaimer}</div>
          </>}

          {!plan && !error && <div className="panel production-loading"><LoaderCircle size={20} className="spin"/>Preparing your production plan from the latest sales data…</div>}
          <footer className="page-footer"><span>SECONDServe <b>·</b> Build smarter batches, one day at a time.</span><span>Recommendations are decision support, not automatic production orders.</span></footer>
        </div>
      </section>
    </main>
  );
}

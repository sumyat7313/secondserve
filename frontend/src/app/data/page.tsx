
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import Link from "next/link";
import {
  Activity,
  BarChart3,
  Bell,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Database,
  Download,
  FileSpreadsheet,
  FileUp,
  Gauge,
  Leaf,
  LoaderCircle,
  Package,
  RefreshCw,
  Recycle,
  ShoppingBasket,
  TrendingUp,
  Upload,
  Wheat,
  XCircle,
} from "lucide-react";

import {
  getProducts,
  getStorageStatus,
  uploadSalesCsv,
} from "@/lib/api";
import type {
  ProductSummary,
  ProductsResponse,
  StorageStatusResponse,
} from "@/types";

const MAX_FILE_SIZE = 5 * 1024 * 1024;

function formatStorage(value: string) {
  return value
    .replaceAll("_", " ")
    .replaceAll("+", " + ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function formatCurrency(value: number | null) {
  if (value == null) return "—";

  return new Intl.NumberFormat("en-SG", {
    style: "currency",
    currency: "SGD",
    maximumFractionDigits: 2,
  }).format(value);
}

export default function DataPage() {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [products, setProducts] = useState<ProductSummary[]>([]);
  const [productSource, setProductSource] = useState("");
  const [storage, setStorage] = useState<StorageStatusResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [warning, setWarning] = useState("");

  const refreshData = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const [productData, storageData]: [
        ProductsResponse,
        StorageStatusResponse,
      ] = await Promise.all([getProducts(), getStorageStatus()]);

      setProducts(productData.products);
      setProductSource(productData.source);
      setStorage(storageData);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not load data and storage information.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshData();
  }, [refreshData]);

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];

    if (!file) return;

    setError("");
    setSuccess("");
    setWarning("");

    if (!file.name.toLowerCase().endsWith(".csv")) {
      setError("Please select a CSV file.");
      event.target.value = "";
      return;
    }

    if (file.size > MAX_FILE_SIZE) {
      setError("This file is larger than 5 MB. Please choose a smaller CSV.");
      event.target.value = "";
      return;
    }

    setUploading(true);

    try {
      const result = await uploadSalesCsv(file);

      setSuccess(
        `Successfully imported ${result.imported_rows.toLocaleString("en-SG")} rows. Your local sales history now contains ${result.total_local_rows.toLocaleString("en-SG")} rows.`,
      );

      if (result.warning) {
        setWarning(
          `The local import succeeded, but Supabase synchronisation reported a warning: ${result.warning}`,
        );
      } else if (result.supabase_rows_synced > 0) {
        setSuccess(
          (current) =>
            `${current} ${result.supabase_rows_synced.toLocaleString("en-SG")} rows were also synced to Supabase.`,
        );
      }

      await refreshData();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "CSV import failed.",
      );
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  }

  function downloadTemplate() {
    const csv = [
      "date,product_name,units_sold,selling_price,production_cost,promotion,units_produced,opening_stock,discarded_units,stockout_flag",
      "2026-11-01,Sourdough Loaf,24,6.50,2.10,false,28,5,2,false",
      "2026-11-01,Butter Croissant,36,3.20,1.10,true,40,4,1,false",
    ].join("\n");

    const blob = new Blob([csv], {
      type: "text/csv;charset=utf-8;",
    });

    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");

    anchor.href = url;
    anchor.download = "secondserve_sales_template.csv";
    anchor.click();

    URL.revokeObjectURL(url);
  }

  const supabaseConnected = storage?.supabase_connected ?? false;

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark">
            <Wheat size={21} strokeWidth={1.8} />
          </div>
          <div>
            <div className="brand-name">
              secondserve<span>.</span>
            </div>
            <div className="brand-caption">BAKERY INTELLIGENCE</div>
          </div>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-avatar">DL</div>
          <div className="workspace-copy">
            <strong>Daily Loaf Bakery</strong>
            <span>Demo workspace</span>
          </div>
          <ChevronDown size={15} className="muted-icon" />
        </div>

        <div className="nav-label">WORKSPACE</div>

        <nav className="side-nav" aria-label="Main navigation">
          <Link className="nav-item" href="/">
            <Gauge size={17} />
            Overview
          </Link>
          <Link className="nav-item" href="/forecast">
            <TrendingUp size={17} />
            Demand forecast
          </Link>
          <Link className="nav-item" href="/production">
            <ShoppingBasket size={17} />
            Production planner
          </Link>
          <Link className="nav-item" href="/surplus">
            <Recycle size={17} />
            Surplus rescue
          </Link>
          <Link className="nav-item" href="/performance">
            <BarChart3 size={17} />
            Performance
          </Link>
        </nav>

        <div className="sidebar-bottom">
          <div className="impact-card">
            <div className="impact-icon">
              <Leaf size={17} />
            </div>
            <strong>Make every batch count.</strong>
            <p>Better forecasts. Smarter production. Less food waste.</p>
          </div>

          <Link className="nav-item active" href="/data">
            <Database size={17} />
            Data &amp; imports
          </Link>

          <a
            className="nav-item"
            href="https://www.nea.gov.sg/our-services/waste-management/waste-statistics-and-overall-recycling"
            target="_blank"
            rel="noreferrer"
          >
            <CircleHelp size={17} />
            About food waste
          </a>

          <div className="profile-row">
            <div className="profile-avatar">D</div>
            <div>
              <strong>Demo operator</strong>
              <span>Bakery manager</span>
            </div>
            <ChevronDown size={14} />
          </div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> <strong>Data &amp; imports</strong>
          </div>

          <div className="topbar-actions">
            <div
              className={`connection-pill ${
                storage
                  ? supabaseConnected
                    ? "online"
                    : "offline"
                  : "pending"
              }`}
            >
              <span className="status-dot" />
              {storage
                ? supabaseConnected
                  ? "Supabase connected"
                  : "Local storage mode"
                : "Checking storage"}
            </div>

            <button
              className="icon-button"
              aria-label="Notifications"
              type="button"
            >
              <Bell size={18} />
              <i />
            </button>

            <div className="date-chip">
              <CalendarDays size={15} />
              Data workspace
            </div>
          </div>
        </header>

        <div className="content-wrap data-page">
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                <Database size={13} />
                DATA MANAGEMENT
              </div>
              <h1>Data &amp; imports<span>.</span></h1>
              <p>
                Manage your bakery sales history and keep your forecasting
                data up to date.
              </p>
            </div>

            <button
              className="secondary-button"
              onClick={() => void refreshData()}
              disabled={loading || uploading}
              type="button"
            >
              {loading ? (
                <LoaderCircle size={16} className="spin" />
              ) : (
                <RefreshCw size={15} />
              )}
              Refresh data
            </button>
          </div>

          {error && (
            <div className="alert error-alert">
              <XCircle size={17} />
              <div>
                <strong>Something needs attention</strong>
                <span>{error}</span>
              </div>
            </div>
          )}

          {success && (
            <div className="alert success-alert">
              <CheckCircle2 size={17} />
              <span>{success}</span>
            </div>
          )}

          {warning && (
            <div className="alert error-alert">
              <Activity size={17} />
              <div>
                <strong>Storage sync warning</strong>
                <span>{warning}</span>
              </div>
            </div>
          )}

          <section className="data-storage-grid">
            <article className="metric-card">
              <div className="metric-top">
                <span>Sales records</span>
                <span className="metric-icon green">
                  <FileSpreadsheet size={17} />
                </span>
              </div>
              <div className="metric-value">
                {loading ? "—" : products.reduce(
                  (total, product) => total + product.sales_days,
                  0,
                ).toLocaleString("en-SG")}
                <small> rows</small>
              </div>
              <div className="metric-foot">
                <span className="metric-note">Across the product catalogue</span>
              </div>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Tracked products</span>
                <span className="metric-icon amber">
                  <Package size={17} />
                </span>
              </div>
              <div className="metric-value">
                {loading ? "—" : products.length}
                <small> SKUs</small>
              </div>
              <div className="metric-foot">
                <span className="metric-note">Distinct product names</span>
              </div>
            </article>

            <article className="metric-card">
              <div className="metric-top">
                <span>Storage connection</span>
                <span className="metric-icon blue">
                  <Database size={17} />
                </span>
              </div>
              <div className="metric-value data-status-value">
                {storage
                  ? supabaseConnected
                    ? "Connected"
                    : "Local"
                  : "—"}
              </div>
              <div className="metric-foot">
                <span className="metric-note">
                  {storage?.local_csv_available
                    ? "Local CSV available"
                    : "Local CSV not detected"}
                </span>
              </div>
            </article>
          </section>

          <section className="panel data-upload-panel">
            <div className="panel-header">
              <div>
                <div className="section-kicker">SALES DATA PIPELINE</div>
                <h2>Import historical sales</h2>
                <p>
                  Upload a CSV file to update the sales history used by
                  SecondServe.
                </p>
              </div>
              <div className="round-icon">
                <Upload size={18} />
              </div>
            </div>

            <div
              className={`data-upload-zone ${
                uploading ? "is-uploading" : ""
              }`}
              onClick={() => {
                if (!uploading) fileInputRef.current?.click();
              }}
              onKeyDown={(event) => {
                if (
                  !uploading &&
                  (event.key === "Enter" || event.key === " ")
                ) {
                  event.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              role="button"
              tabIndex={uploading ? -1 : 0}
              aria-label="Choose a sales CSV file"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,text/csv"
                onChange={handleUpload}
                disabled={uploading}
                hidden
              />

              <span className="data-upload-icon">
                {uploading ? (
                  <LoaderCircle size={24} className="spin" />
                ) : (
                  <FileUp size={24} />
                )}
              </span>

              <strong>
                {uploading
                  ? "Importing your sales data..."
                  : "Choose a CSV file to upload"}
              </strong>

              <span>
                {uploading
                  ? "Please keep this page open while the import completes."
                  : "Select a file from your computer"}
              </span>

              <small>CSV format · Maximum file size 5 MB</small>
            </div>

            <div className="data-upload-actions">
              <button
                className="primary-button"
                onClick={() => fileInputRef.current?.click()}
                disabled={uploading}
                type="button"
              >
                {uploading ? (
                  <LoaderCircle size={16} className="spin" />
                ) : (
                  <FileUp size={16} />
                )}
                {uploading ? "Importing..." : "Select CSV file"}
              </button>

              <button
                className="secondary-button"
                onClick={downloadTemplate}
                type="button"
              >
                <Download size={15} />
                Download CSV template
              </button>
            </div>

            <div className="import-note">
              <CheckCircle2 size={14} />
              Your file is validated before it is saved. Imports happen
              immediately after validation; there is no preview or
              confirmation step.
            </div>
          </section>

          <section className="data-info-grid">
            <article className="panel">
              <div className="panel-header compact">
                <div>
                  <div className="section-kicker">CSV FORMAT</div>
                  <h2>Required columns</h2>
                  <p>Every uploaded file must include these fields.</p>
                </div>
                <div className="round-icon">
                  <FileSpreadsheet size={18} />
                </div>
              </div>

              <div className="data-column-list">
                <div>
                  <code>date</code>
                  <span>Sales date, such as 2026-11-01</span>
                </div>
                <div>
                  <code>product_name</code>
                  <span>Product name, such as Sourdough Loaf</span>
                </div>
                <div>
                  <code>units_sold</code>
                  <span>Whole-number quantity sold</span>
                </div>
              </div>

              <div className="data-alias-note">
                Accepted aliases include <code>sales_date</code>,
                <code> transaction_date</code>, <code>product</code>,
                <code> item</code>, <code>quantity_sold</code> and
                <code> sales_units</code>.
              </div>
            </article>

            <article className="panel">
              <div className="panel-header compact">
                <div>
                  <div className="section-kicker">OPTIONAL FIELDS</div>
                  <h2>Enrich your dataset</h2>
                  <p>These fields support deeper operational analysis.</p>
                </div>
                <div className="round-icon">
                  <Activity size={18} />
                </div>
              </div>

              <div className="data-optional-list">
                <span><code>selling_price</code> Selling price per unit</span>
                <span><code>production_cost</code> Production cost per unit</span>
                <span><code>promotion</code> Promotion flag (true/false)</span>
                <span><code>units_produced</code> Units produced</span>
                <span><code>opening_stock</code> Opening inventory</span>
                <span><code>discarded_units</code> Units discarded</span>
                <span><code>stockout_flag</code> Stockout flag (true/false)</span>
              </div>
            </article>
          </section>

          <section className="panel data-storage-panel">
            <div className="panel-header">
              <div>
                <div className="section-kicker">DATABASE STATUS</div>
                <h2>Storage &amp; connection</h2>
                <p>
                  Current storage configuration reported by the backend.
                </p>
              </div>
              <div className="round-icon">
                <Database size={18} />
              </div>
            </div>

            {storage ? (
              <>
                <div className="data-connection-message">
                  <span
                    className={`status-dot ${
                      supabaseConnected ? "connected" : "disconnected"
                    }`}
                  />
                  <div>
                    <strong>
                      {supabaseConnected
                        ? "Supabase is reachable"
                        : "Local CSV storage is active"}
                    </strong>
                    <p>{storage.message}</p>
                  </div>
                </div>

                <div className="data-storage-rows">
                  <div>
                    <span>Sales data</span>
                    <strong>{formatStorage(storage.sales_storage)}</strong>
                  </div>
                  <div>
                    <span>Surplus outcomes</span>
                    <strong>
                      {formatStorage(storage.surplus_events_storage)}
                    </strong>
                  </div>
                  <div>
                    <span>Forecasts</span>
                    <strong>{formatStorage(storage.forecast_storage)}</strong>
                  </div>
                  <div>
                    <span>Production plans</span>
                    <strong>
                      {formatStorage(storage.production_storage)}
                    </strong>
                  </div>
                  <div>
                    <span>Supabase configured</span>
                    <strong>
                      {storage.supabase_configured ? "Yes" : "No"}
                    </strong>
                  </div>
                  <div>
                    <span>Local CSV available</span>
                    <strong>
                      {storage.local_csv_available ? "Yes" : "No"}
                    </strong>
                  </div>
                </div>
              </>
            ) : (
              <div className="data-empty-state">
                {loading
                  ? "Checking storage configuration..."
                  : "Storage information is unavailable. Check that the API is running."}
              </div>
            )}
          </section>

          <section className="panel data-products-panel">
            <div className="panel-header">
              <div>
                <div className="section-kicker">PRODUCT CATALOGUE</div>
                <h2>Products in your sales history</h2>
                <p>
                  Product-level summaries derived from the currently active
                  sales data source.
                </p>
              </div>
              <span className="data-source-chip">
                {productSource
                  ? formatStorage(productSource)
                  : "Source unavailable"}
              </span>
            </div>

            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>PRODUCT</th>
                    <th>SALES RECORDS</th>
                    <th>AVG. SELLING PRICE</th>
                    <th>AVG. PRODUCTION COST</th>
                  </tr>
                </thead>
                <tbody>
                  {products.length ? (
                    products.map((product) => (
                      <tr key={product.product_name}>
                        <td>
                          <div className="product-cell">
                            <span className="product-dot">
                              <Wheat size={14} />
                            </span>
                            <strong>{product.product_name}</strong>
                          </div>
                        </td>
                        <td>{product.sales_days.toLocaleString("en-SG")}</td>
                        <td>
                          {formatCurrency(product.average_selling_price)}
                        </td>
                        <td>
                          {formatCurrency(product.average_production_cost)}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={4} className="empty-row">
                        {loading
                          ? "Loading product catalogue..."
                          : "No products found. Import a valid sales CSV to get started."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel data-rules-panel">
            <div className="panel-header compact">
              <div>
                <div className="section-kicker">IMPORTANT</div>
                <h2>How imports affect your data</h2>
              </div>
              <div className="round-icon">
                <Activity size={18} />
              </div>
            </div>

            <ul className="data-rules-list">
              <li>
                Each row represents one product on one date. Duplicate
                date/product combinations within the same file are rejected.
              </li>
              <li>
                If an uploaded row matches an existing date and product in
                the local CSV, the incoming row replaces the existing row.
              </li>
              <li>
                If Supabase is available, incoming rows are also synchronised
                there. A sync warning means the local import may have
                succeeded even though the remote sync did not.
              </li>
              <li>
                Missing optional numeric values are accepted. Negative
                quantities and prices, invalid numbers, and fractional
                quantities are rejected.
              </li>
            </ul>
          </section>

          <div className="data-demo-note">
            <Activity size={15} />
            If you are using the bundled SecondServe demo dataset, its sales
            records are synthetic and should not be presented as actual
            bakery operating results.
          </div>

          <footer className="page-footer">
            <span>
              SECONDServe <b>·</b> Build smarter batches, one day at a time.
            </span>
            <span>Validate imported data before operational use.</span>
          </footer>
        </div>
      </section>
    </main>
  );
}

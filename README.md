# SecondServe - bakery demand & surplus intelligence

SecondServe is a full-stack starter project for independent bakeries. This foundation includes a Next.js dashboard, a FastAPI backend, a synthetic 120-day sales dataset, CSV validation/import, an interpretable seasonal demand baseline, chronological backtesting, and an optional Supabase persistence layer.

You can try the deployed app without installing anything: [secondserve-eta.vercel.app](https://secondserve-eta.vercel.app).

> **Dataset notice:** `data/sales.csv` is simulated data generated for development and demonstration. It is not actual bakery operating data and must not be presented as measured real-world impact.

## What changed for submission readiness

- Surplus outcome quantities are no longer capped at the projected surplus. The projection is an estimate. An action of `none` still requires zero units.
- Refreshing surplus data, or changing the analysis date, clears stock and sales drafts so yesterday's count cannot be reused by accident.
- The selected analysis date is labelled as a forecast day. The sales field is "sold so far on the selected date".
- Surplus history is visible before a new analysis, and a saved outcome reports the storage mode.
- API validation errors return the actual message instead of a generic failure.
- Performance analytics include a rescue rate: rescued units (markdown, redistribution, staff meal) divided by rescued plus discarded units.
- Surplus analysis uses the 14-day forecast window that starts on the next bakery day, so a gap after the last historical sale does not break the demo.

## What works in this starter

- **Dashboard:** seven-day demand forecast, product-level forecast table, model backtest metrics, API health indicator, and CSV upload UI.
- **CSV pipeline:** accepts required columns `date`, `product_name`, and `units_sold`; validates dates, non-negative quantities, booleans, and duplicate product/date rows.
- **Forecast baseline:** median sales for the same weekday over the prior eight weeks, with transparent fallbacks when history is sparse.
- **Backtesting:** rolling-origin evaluation that only uses data dated before each test day. Rows marked as stockouts are excluded from model evaluation because recorded sales may understate unconstrained demand.
- **Prediction ranges:** approximate ranges derived from recent chronological backtest residuals. These are not calibrated guarantees.
- **Supabase:** schema for products, sales, forecasts, production recommendations, and surplus events. The backend can read/write sales using a server-side service-role key; local CSV remains the fallback.

## 1. Project structure

```text
secondserve/
├── README.md
├── data/
│   └── sales.csv                     # 120 days × 8 synthetic bakery products
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                   # FastAPI endpoints
│   │   └── services/
│   │       ├── data_pipeline.py      # CSV parsing and validation
│   │       ├── forecasting.py        # Seasonal baseline + backtest
│   │       └── storage.py            # Local CSV + optional Supabase
│   ├── scripts/
│   │   ├── generate_synthetic_data.py
│   │   └── seed_supabase.py
│   └── tests/
├── frontend/
│   ├── package.json
│   └── src/
│       ├── app/                      # Next.js UI
│       ├── lib/api.ts                 # API client
│       └── types/
└── supabase/
    └── schema.sql
```

## 2. Prerequisites

- Python 3.10 or newer (Python 3.11 recommended)
- Node.js 20 or newer and npm
- VS Code
- A Supabase project only if you want cloud persistence; local development does not require one

## 3. Run the backend locally

Open a terminal at the repository root (`secondserve/`).

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
cp .env.example .env
python -m backend.scripts.generate_synthetic_data --days 120 --seed 42
uvicorn backend.app.main:app --reload --port 8000
```

### Windows PowerShell

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
Copy-Item .env.example .env
python -m backend.scripts.generate_synthetic_data --days 120 --seed 42
uvicorn backend.app.main:app --reload --port 8000
```

Useful backend URLs:

- Health: http://localhost:8000/api/health
- Forecast: http://localhost:8000/api/forecast?days=7
- Backtest: http://localhost:8000/api/forecast/backtest?test_days=28
- Products: http://localhost:8000/api/products
- Interactive API docs: http://localhost:8000/docs

The backend reads `data/sales.csv` by default. Set `DATA_FILE` in `.env` to use a different local CSV path.

## 4. Run the frontend locally

Open a second terminal:

```bash
cd frontend
npm install
```

Create `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Then start Next.js:

```bash
npm run dev
```

Open http://localhost:3000. Keep the backend running in the first terminal.

## 5. CSV upload format

Required columns:

| Column | Type | Description |
|---|---|---|
| `date` | `YYYY-MM-DD` | Sales date |
| `product_name` | text | Product or SKU name |
| `units_sold` | integer ≥ 0 | Observed units sold |

Optional columns:

| Column | Type | Description |
|---|---|---|
| `selling_price` | number ≥ 0 | Unit selling price |
| `production_cost` | number ≥ 0 | Unit production cost |
| `promotion` | boolean | Whether a promotion was active |
| `units_produced` | integer ≥ 0 | Units produced that day |
| `opening_stock` | integer ≥ 0 | Usable stock at opening |
| `discarded_units` | integer ≥ 0 | Units recorded as discarded |
| `stockout_flag` | boolean | True if the product stocked out; the baseline excludes these observations from training/evaluation |

Accepted boolean values: `true`/`false`, `yes`/`no`, and `1`/`0`. Common aliases `sales_date`, `product`, `item`, and `quantity_sold` are accepted. There must be no more than one row for each date/product pair; aggregate transaction-level records before import.

A sample dataset is included at `data/sales.csv`. The API upload is limited to 5 MB. Import rows are merged into the local CSV by `(date, product_name)`; newly uploaded rows replace matching local rows. When Supabase is configured, uploaded rows are also upserted remotely.

## 6. Regenerate synthetic data

```bash
# From repository root; default is 120 days, seed 42, ending yesterday.
python -m backend.scripts.generate_synthetic_data --days 120 --seed 42

# Reproducible custom end date and output path.
python -m backend.scripts.generate_synthetic_data --days 180 --seed 7 --end-date 2026-11-20 --output data/sales.csv
```

The generator creates eight products with weekday demand patterns, gradual trend, occasional promotions, production variation, surplus, and some stockout days. It does not create a separate latent-demand column, so the forecasting model only sees observable sales and the stockout flag.

## 7. Supabase setup (optional)

1. Create a Supabase project.
2. Open **SQL Editor** in the Supabase dashboard.
3. Run all statements in `supabase/schema.sql`.
4. Copy the project URL and service-role key into the root `.env` file:

```dotenv
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=YOUR_SERVER_SIDE_SERVICE_ROLE_KEY
```

5. Restart the backend.
6. To upload the included synthetic history to Supabase once, run from the repository root:

```bash
python -m backend.scripts.seed_supabase
```

The backend prefers Supabase sales records when it can read them and they are non-empty; otherwise, it falls back to `data/sales.csv`. CSV uploads always update the local file and are also synced to Supabase when credentials are configured.

**Security:** keep `SUPABASE_SERVICE_ROLE_KEY` in the backend environment only. Never put it in `frontend/.env.local`, a `NEXT_PUBLIC_*` variable, browser code, screenshots, or Git. The starter enables Row Level Security and intentionally creates no anon/authenticated access policies. The service-role key bypasses RLS, so do not expose the unauthenticated API as a public production service. Before a real multi-bakery pilot, implement authentication, tenant/business ownership columns, authorization checks, and tenant-scoped RLS policies.

## 8. Run tests

From repository root, with the virtual environment active:

```bash
pytest backend/tests -q
```

## 9. Forecasting methodology and limitations

The first model is intentionally an explainable baseline, not the final ML model:

1. For a target date, find up to eight weeks of earlier observations for the same product and weekday.
2. Predict using their median, which is less sensitive to outlier days than a mean.
3. If there are fewer than two matching weekdays, use the recent 28-day product median when at least three observations exist; otherwise use the product's historical median.
4. Estimate prediction ranges from residuals generated by chronological rolling-origin backtesting. Product-level residuals are used when enough observations exist; otherwise a global residual range is used.
5. Compare the seasonal weekday median with a simple same-weekday-last-week benchmark.

Important caveats:

- A median baseline cannot learn complex promotion, holiday, weather, or price effects. The next modelling milestone should compare LightGBM or scikit-learn HistGradientBoosting against this baseline using the exact same chronological folds.
- If a product stocks out, observed sales are censored demand. This starter excludes stockout-flagged observations; a stronger later version should model lost sales or treat demand as censored.
- The synthetic data intentionally contains operational noise. Results on it are a software demonstration, not evidence of real-world accuracy.
- Prediction intervals are rough empirical ranges. Calibrate coverage on untouched chronological holdouts before showing them as probabilistic confidence intervals.
- The API currently has no user authentication or per-business data isolation. Run it locally or behind trusted access only until those controls are implemented.
- Production recommendations use a Newsvendor model. A product is marked ready only after its stock or salvage value is edited. Unedited rows stay estimates.
- Surplus projections assume sales are spread evenly across operating hours. Actual outcome quantities may exceed the projection. Food safety is not decided by the app.
- Forecasts, production plans and inventory snapshots are stored only when Supabase is configured. Without it, sales imports and surplus events still save to local CSV files.

## 10. Suggested next milestones

1. Deploy the frontend and API with production environment variables, keeping the Supabase secret on the server.
2. Verify every Supabase write path: sales, forecasts, production plans, inventory snapshots and surplus events.
3. Record the demo video, capture screenshots and complete the Devpost submission.
4. Add authentication, business workspaces, audit logs, and safe data isolation before any external pilot.

## 11. Deploy

The demo is two services. The API holds the forecasting code and the sales file. The website only talks to that API.

1. Deploy the API from this repository with the included `Dockerfile` and `render.yaml`. Render should mount a disk at `/var/data` so imports and surplus events survive a restart. Leave `SUPABASE_URL` and `SUPABASE_SECRET_KEY` empty unless you want the database. Never put that secret in the website project.
2. After the API has a public URL, deploy `frontend/` to Vercel with `NEXT_PUBLIC_API_URL` set to that URL, including `https://` and without a trailing slash.
3. Open the website, confirm the overview says the API is connected, then run one forecast, one production plan, and one surplus outcome.

`FRONTEND_ORIGIN_REGEX` defaults to Vercel site addresses so the browser is allowed to call the API. Add any other site to `FRONTEND_ORIGINS`.


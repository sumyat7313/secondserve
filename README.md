# SecondServe

SecondServe helps an independent bakery decide what to bake, and what to do with what is left. It forecasts demand, turns that forecast into a production quantity, estimates surplus during the day, and keeps a backtest, a simulation, and a saved outcome separate.

Try it without installing anything: [secondserve-eta.vercel.app](https://secondserve-eta.vercel.app).

The included sales history is synthetic. It demonstrates the software. It is not a real bakery's waste, and it must not be presented as measured impact.

## What you can do

- **Forecast.** See the next seven days of demand for each product, and which model was selected.
- **Plan the bake.** A newsvendor calculation weighs running out against leftovers, then subtracts stock already on hand.
- **Rescue leftovers.** Enter the stock on the shelf. The app estimates what may still be unsold at close, and a person records a markdown, a donation, or a discard.
- **Check the evidence.** Forecast error, a simulated change in leftovers, and recorded outcomes are shown as three different things.
- **Import sales.** Replace the bundled history with a CSV. Rows are validated before they are stored.

## How a decision is made

The forecast is a median of the same weekday over the recent history. A gradient boosting model is trained and scored on the same time-ordered backtest. It is used only if it beats the weekday median by at least 2% MAE, with enough holdout rows. On the included data it does not, so the weekday median is what the product ships.

A forecast is not a bake quantity. The production page prices the cost of running out against the cost of leftovers. If a stock figure was inferred from an old sales row instead of counted, the page says so.

Surplus analysis spreads that day's forecast evenly across the opening hours. The result is an estimate. A recorded action can be larger than the estimate. The app does not decide whether the food is safe to give away.

Refreshing the surplus page, or changing the date, clears the stock and sales drafts so yesterday's count is not reused.

## Project structure

```text
secondserve/
├── data/sales.csv                         # synthetic sales history
├── backend/
│   ├── main.py                            # API entry used by Vercel
│   ├── app/main.py                        # API entry used locally
│   ├── app/services/                      # forecast, production, surplus, storage
│   ├── scripts/generate_synthetic_data.py
│   └── tests/
├── frontend/                              # Next.js app
├── supabase/schema.sql
└── vercel.json                            # website + API on one deployment
```

## Run it locally

You need Python 3.10 or newer and Node.js 20 or newer. Supabase is optional.

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn backend.app.main:app --reload --port 8000
```

On Windows PowerShell, use `py -m venv .venv`, `.venv\Scripts\Activate.ps1`, and `Copy-Item .env.example .env`.

In a second terminal:

```bash
cd frontend
npm install
```

Create `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

```bash
npm run dev
```

Open http://localhost:3000 and leave the API running.

Useful API URLs:

- Health: http://localhost:8000/api/health
- Forecast: http://localhost:8000/api/forecast?days=7
- Backtest: http://localhost:8000/api/forecast/backtest?test_days=28
- Products: http://localhost:8000/api/products
- Docs: http://localhost:8000/docs

The API reads `data/sales.csv` unless `DATA_FILE` is set, and uses `backend/data/sales.csv` if the first file is missing.

## CSV format

Required columns:

| Column | Type | Description |
|---|---|---|
| `date` | `YYYY-MM-DD` | Sales date |
| `product_name` | text | Product name |
| `units_sold` | integer ≥ 0 | Units sold |

Optional columns: `selling_price`, `production_cost`, `promotion`, `units_produced`, `opening_stock`, `discarded_units`, `stockout_flag`.

Booleans may be `true`/`false`, `yes`/`no`, or `1`/`0`. Aliases `sales_date`, `product`, `item`, and `quantity_sold` are accepted. Only one row is allowed for each date and product. Uploads are limited to 5 MB. A new row replaces a local row with the same date and product. If Supabase is configured, the upload is written there too.

Stockout rows are left out of forecast training and evaluation, because the recorded sales may be lower than the demand.

## Regenerate the sample data

```bash
python -m backend.scripts.generate_synthetic_data --days 120 --seed 42
python -m backend.scripts.generate_synthetic_data --days 180 --seed 7 --end-date 2026-11-20 --output data/sales.csv
```

The generator builds eight products with weekday patterns, a gradual trend, promotions, and some stockouts. The model only sees observed sales and the stockout flag.

## Supabase (optional)

1. Create a project and run `supabase/schema.sql` in the SQL editor.
2. Put the project URL and secret key in the root `.env`. Do not commit that file.

```dotenv
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SECRET_KEY=YOUR_SERVER_SIDE_SECRET_KEY
```

3. Restart the API. To load the synthetic history once:

```bash
python -m backend.scripts.seed_supabase
```

When Supabase has sales rows, the API prefers them. Otherwise it uses the CSV. A legacy `SUPABASE_SERVICE_ROLE_KEY` is still accepted.

Keep the secret on the server. Never put it in `frontend/.env.local`, a `NEXT_PUBLIC_*` variable, browser code, or Git. Row Level Security is on, and there is no anonymous access policy. The secret bypasses that. This API has no user accounts or per-bakery isolation, so do not expose it as a multi-tenant production service.

## Tests

```bash
pytest backend/tests -q
```

## Limits

- The weekday median does not learn weather, holidays, or price. Gradient boosting is already compared against it on the same chronological folds, and it is selected only when the improvement is large enough.
- Prediction ranges come from backtest residuals. They are not calibrated confidence intervals.
- Surplus assumes sales are spread evenly through the opening hours.
- Production quantities that still use inferred stock are estimates.
- Forecasts, production plans, and inventory snapshots are stored only when Supabase is configured. Sales imports and surplus events can still be saved locally.
- There is no login. Run a private copy locally, or treat the public demo as a demonstration on synthetic data.

## Deploy

The public demo is one Vercel project. `vercel.json` runs the FastAPI service and the Next.js app together, and sends `/api/*` to the API. Set `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in the Vercel project environment, not in the repository. Leave them empty to run on the bundled CSV.

`render.yaml` and the `Dockerfile` can host the API on its own. Point the frontend at that API with `NEXT_PUBLIC_API_URL`, including `https://` and no trailing slash. `FRONTEND_ORIGIN_REGEX` allows Vercel site addresses. Add any other site to `FRONTEND_ORIGINS`.

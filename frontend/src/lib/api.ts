import type { BacktestResponse, ForecastResponse, ProductionInventoryInput, ProductionPlanResponse, SurplusAnalysisRequest, SurplusAnalysisResponse, SurplusOutcomeEvent, SurplusOutcomeRequest, PerformanceAnalyticsResponse, ProductsResponse, StorageStatusResponse} from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function errorMessage(payload: unknown): string {
  if (!payload || typeof payload !== "object") return "The API request failed.";
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (typeof item === "string") return item;
      if (item && typeof item === "object" && "msg" in item) {
        return String((item as { msg: unknown }).msg).replace(/^Value error,\s*/i, "");
      }
      return "";
    }).filter(Boolean);
    if (parts.length) return parts.join(" ");
  }
  return "The API request failed.";
}

async function parseResponse<T>(response: Response): Promise<T> {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(errorMessage(payload));
  }
  return payload as T;
}

export async function getForecast(days = 7): Promise<ForecastResponse> {
  const response = await fetch(`${API_BASE}/api/forecast?days=${days}`, { cache: "no-store" });
  return parseResponse<ForecastResponse>(response);
}

export async function getBacktest(days = 28): Promise<BacktestResponse> {
  const response = await fetch(`${API_BASE}/api/forecast/backtest?test_days=${days}`, { cache: "no-store" });
  return parseResponse<BacktestResponse>(response);
}

export async function uploadSalesCsv(file: File): Promise<{
  imported_rows: number;
  total_local_rows: number;
  storage: string;
  supabase_rows_synced: number;
  warning?: string | null;
}> {
  const body = new FormData();
  body.append("file", file);

  const response = await fetch(`${API_BASE}/api/sales/import`, {
    method: "POST",
    body,
  });

  return parseResponse(response);
}

export async function getProducts(): Promise<ProductsResponse> {
  const response = await fetch(`${API_BASE}/api/products`, {
    cache: "no-store",
  });

  return parseResponse<ProductsResponse>(response);
}

export async function getStorageStatus(): Promise<StorageStatusResponse> {
  const response = await fetch(`${API_BASE}/api/storage/status`, {
    cache: "no-store",
  });

  return parseResponse<StorageStatusResponse>(response);
}

export async function getHealth(): Promise<{ status: string; supabase_configured: boolean }> {
  const response = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
  return parseResponse(response);
}

export async function getProductionPlan(
  inventory: ProductionInventoryInput[] = [],
): Promise<ProductionPlanResponse> {
  const response = await fetch(`${API_BASE}/api/production/plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ inventory }),
    cache: "no-store",
  });
  return parseResponse<ProductionPlanResponse>(response);
}


export async function analyzeSurplus(request: SurplusAnalysisRequest): Promise<SurplusAnalysisResponse> {
  const response = await fetch(`${API_BASE}/api/surplus/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    cache: "no-store",
  });
  return parseResponse<SurplusAnalysisResponse>(response);
}

export async function getSurplusEvents(limit = 50): Promise<{ events: SurplusOutcomeEvent[]; storage: string }> {
  const response = await fetch(`${API_BASE}/api/surplus/events?limit=${limit}`, { cache: "no-store" });
  return parseResponse<{ events: SurplusOutcomeEvent[]; storage: string }>(response);
}

export async function recordSurplusOutcome(request: SurplusOutcomeRequest): Promise<{ event: SurplusOutcomeEvent; storage: string; warning?: string | null }> {
  const response = await fetch(`${API_BASE}/api/surplus/events`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    cache: "no-store",
  });
  return parseResponse<{ event: SurplusOutcomeEvent; storage: string; warning?: string | null }>(response);
}

export async function getPerformanceAnalytics(testDays = 28): Promise<PerformanceAnalyticsResponse> {
  const response = await fetch(`${API_BASE}/api/analytics/performance?test_days=${testDays}`, { cache: "no-store" });
  return parseResponse<PerformanceAnalyticsResponse>(response);
}

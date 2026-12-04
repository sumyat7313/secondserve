export interface ForecastRecord {
  date: string;
  product_name: string;
  predicted_demand: number;
  lower_bound: number;
  upper_bound: number;
  method: string;
  training_observations: number;
}

export interface ForecastResponse {
  model: string;
  generated_at: string;
  last_observed_date: string;
  horizon_days: number;
  forecasts: ForecastRecord[];
  interval_note: string;
  data_source: string;
  model_selection?: {
    selected_model: string;
    selection_reason: string;
    mae_improvement_vs_seasonal: number | null;
    comparison_observations: number;
  };
  model_comparison?: Record<string, MetricSet>;
}

export interface MetricSet {
  mae: number | null;
  wape: number | null;
  observations: number;
  bias: number | null;
  rmse?: number | null;
}

export interface ForecastModelComparison {
  selected_model: string;
  selection_reason: string;
  minimum_mae_improvement_required: number;
  minimum_test_observations: number;
  test_days: number;
  sampled_test_dates: number;
  date_from: string;
  date_to: string;
  observations: number;
  models: Record<string, MetricSet>;
  mae_improvement_vs_seasonal: number | null;
  training_summary: {
    supervised_rows_available: number;
    median_training_rows_per_fold: number;
    median_training_dates_per_fold: number;
    minimum_training_rows: number;
    minimum_training_dates: number;
  };
  per_product: PerformanceProductMetrics[];
  methodology: string[];
  disclaimer: string;
}

export interface BacktestResponse {
  model: string;
  test_days: number;
  date_from: string;
  date_to: string;
  metrics: {
    seasonal_weekday_median: MetricSet;
    last_week_same_day: MetricSet;
    mae_improvement_vs_last_week: number | null;
    gradient_boosting?: MetricSet;
    selected_model?: string;
    selected_model_metrics?: MetricSet;
  };
  model_comparison?: ForecastModelComparison;
  data_source: string;
}

export interface ProductionPlanProduct {
  production_date: string;
  product_name: string;
  predicted_demand: number;
  lower_bound: number;
  upper_bound: number;
  selling_price: number | null;
  production_cost: number | null;
  salvage_value: number;
  unit_underage_cost: number | null;
  unit_overage_cost: number | null;
  critical_ratio: number | null;
  target_stock: number | null;
  usable_inventory: number;
  inventory_source: string;
  inventory_needs_confirmation: boolean;
  recommended_units: number | null;
  uncertainty_source: string;
  training_observations: number;
  status: "ready" | "verify_inventory" | "needs_cost_data" | "check_unit_economics" | "check_salvage_value";
  explanation: string;
}

export interface ProductionPlanResponse {
  model: string;
  generated_at: string;
  production_date: string;
  last_observed_date: string;
  data_source: string;
  total_recommended_units: number;
  plannable_products: number;
  total_products: number;
  inventory_confirmation_required: boolean;
  products: ProductionPlanProduct[];
  methodology: {
    underage_cost: string;
    overage_cost: string;
    critical_ratio: string;
    demand_quantile: string;
  };
  disclaimer: string;
  persistence?: {
    storage: string;
    saved_rows: number;
    warning?: string | null;
    inventory_snapshots_saved?: number;
    inventory_snapshot_warning?: string;
  };
}

export interface ProductionInventoryInput {
  product_name: string;
  usable_inventory: number;
  salvage_value: number;
}

export interface SurplusInventoryInput {
  product_name: string;
  current_stock: number;
  units_sold_today?: number | null;
  markdown_discount_pct: number;
}

export interface SurplusAnalysisRequest {
  analysis_date?: string | null;
  hours_elapsed: number;
  operating_hours: number;
  inventory: SurplusInventoryInput[];
}

export interface SurplusAnalysisProduct {
  analysis_date: string;
  product_name: string;
  predicted_daily_demand: number;
  daily_lower_bound: number;
  daily_upper_bound: number;
  selling_price: number | null;
  current_stock: number | null;
  units_sold_today: number | null;
  expected_remaining_sales: number | null;
  pace_factor: number;
  pace_factor_applied: boolean;
  projected_surplus_units: number | null;
  projected_stockout_units: number | null;
  markdown_discount_pct: number | null;
  suggested_markdown_price: number | null;
  training_observations: number;
  status: "needs_inventory" | "action_recommended" | "stockout_risk" | "balanced";
  recommendation: string;
  redistribution_review_required: boolean;
}

export interface SurplusAnalysisResponse {
  model: string;
  generated_at: string;
  analysis_date: string;
  last_observed_date: string;
  hours_elapsed: number;
  operating_hours: number;
  hours_remaining: number;
  data_source: string;
  total_products: number;
  analysed_products: number;
  products_with_surplus: number;
  products_at_stockout_risk: number;
  products_needing_inventory: number;
  total_projected_surplus_units: number;
  inventory_snapshots_saved?: number;
  inventory_snapshot_warning?: string;
  products: SurplusAnalysisProduct[];
  assumptions: string[];
  disclaimer: string;
}

export type SurplusAction = "markdown" | "redistribution" | "staff_meal" | "discarded" | "none";

export interface SurplusOutcomeRequest {
  event_date: string;
  product_name: string;
  projected_surplus_units: number;
  action_taken: SurplusAction;
  outcome_units: number;
  notes?: string;
}

export interface SurplusOutcomeEvent extends SurplusOutcomeRequest {
  event_id: string;
  recorded_at: string;
}

export interface PerformancePolicyMetrics {
  name: string;
  observations: number;
  simulated_production_units: number;
  simulated_leftover_units: number;
  simulated_stockout_units: number;
  simulated_cost_exposure: number;
}

export interface PerformanceProductMetrics extends MetricSet {
  product_name: string;
}

export interface PerformanceAnalyticsResponse {
  generated_at: string;
  data_source: string;
  evaluation_period: {
    test_days: number;
    date_from: string;
    date_to: string;
    products: number;
    observations: number;
  };
  forecast_performance: {
    model: string;
    baseline_model: string;
    model_metrics: MetricSet;
    baseline_metrics: MetricSet;
    mae_improvement_vs_baseline: number | null;
    per_product: PerformanceProductMetrics[];
    model_comparison?: Record<string, MetricSet>;
    selection_reason?: string;
    mae_improvement_vs_seasonal?: number | null;
  };
  policy_simulation: {
    label: string;
    baseline: PerformancePolicyMetrics;
    secondserve: PerformancePolicyMetrics;
    comparison: {
      leftover_units_reduction: number;
      leftover_units_reduction_pct: number | null;
      stockout_units_reduction: number;
      stockout_units_reduction_pct: number | null;
      cost_exposure_reduction: number;
      cost_exposure_reduction_pct: number | null;
    };
    skipped_rows: number;
    opening_stock_imputed_zero_rows: number;
  };
  observed_operations: {
    recorded_discarded_units: number;
    recorded_units_sold: number;
    recorded_units_produced: number;
    recorded_discard_rate: number | null;
    rows_in_period: number;
    rows_with_discard_data: number;
    discard_data_completeness: number;
    evidence_label: string;
  };
  surplus_outcomes: {
    events_recorded: number;
    recorded_recovered_units: number;
    recorded_discarded_outcome_units: number;
    recorded_surplus_units: number;
    rescue_rate: number | null;
    actions: Record<string, { events: number; units: number }>;
    evidence_label: string;
  };
  methodology: string[];
  disclaimer: string;
}
export interface ProductSummary {
  product_name: string;
  average_selling_price: number | null;
  average_production_cost: number | null;
  sales_days: number;
}

export interface ProductsResponse {
  source: string;
  products: ProductSummary[];
}

export interface StorageStatusResponse {
  local_csv_available: boolean;
  supabase_configured: boolean;
  supabase_connected: boolean;
  sales_storage: string;
  surplus_events_storage: string;
  forecast_storage: string;
  production_storage: string;
  mode: string;
  message: string;
}

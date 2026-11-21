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
}

export interface MetricSet {
  mae: number | null;
  wape: number | null;
  observations: number;
  bias: number | null;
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
  };
  data_source: string;
}

export type Action = "HOLD" | "REDUCE" | "ADD" | "EXIT" | "WATCH" | "SWITCH_CANDIDATE" | "NO_ACTION";

export interface SettingsStatus {
  has_tushare: boolean;
  has_llm: boolean;
  llm_model: string | null;
  refresh_times: string[];
  strategy_version: string;
  score_config_version: string;
}

export interface Position {
  id: string;
  stock_code: string;
  stock_name: string;
  cost_price: number;
  quantity: number;
  original_reason?: string | null;
  active: boolean;
  opened_at?: string | null;
}

export interface WatchlistItem {
  id: string;
  stock_code: string;
  stock_name: string;
  source_type: "holding" | "self_selected" | "friend_recommended" | "temporary" | "system";
  source_note?: string | null;
  tags: string[];
  active: boolean;
  added_at?: string | null;
}

export interface MarketQuote {
  stock_code: string;
  stock_name: string;
  current_price?: number | null;
  change?: number | null;
  pct_change?: number | null;
  open_price?: number | null;
  high_price?: number | null;
  low_price?: number | null;
  previous_close?: number | null;
  volume?: number | null;
  amount?: number | null;
  turnover_rate?: number | null;
  update_time: string;
  source: string;
  status: string;
}

export interface Diagnosis {
  stock_code: string;
  stock_name: string;
  diagnosis_time: string;
  quote?: MarketQuote | null;
  opportunity_score: number;
  risk_score: number;
  rating: string;
  action: Action;
  reasons: string[];
  risk_flags: string[];
  explanation: string;
  trade_plan: Record<string, unknown>;
  strategy_version: string;
  score_config_version: string;
  ai_commentary?: string | null;
}

export interface AnalyzeResponse {
  positions: Diagnosis[];
  watchlist: Diagnosis[];
}

export interface CompareResponse {
  candidate: Diagnosis;
  holdings: Diagnosis[];
  weakest_holding?: Diagnosis | null;
  edge_gap: number;
  decision: string;
}


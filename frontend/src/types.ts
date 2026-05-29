export type Action = "HOLD" | "REDUCE" | "ADD" | "EXIT" | "WATCH" | "SWITCH_CANDIDATE" | "NO_ACTION";
export type TradeSide = "BUY" | "SELL";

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

export interface TradeRecordInput {
  stock_code: string;
  side: TradeSide;
  price: number;
  quantity: number;
  stock_name?: string | null;
  trade_time?: string | null;
  execution_type: string;
  notes?: string | null;
}

export interface TradeRecord extends TradeRecordInput {
  id: string;
  stock_name: string;
  amount: number;
  realized_pnl?: number | null;
  position_after_quantity: number;
  position_after_cost_price?: number | null;
  created_at?: string | null;
}

export interface TradeRecordResult {
  record: TradeRecord;
  position?: Position | null;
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

export interface IndexQuote {
  code: string;
  name: string;
  current_price?: number | null;
  change?: number | null;
  pct_change?: number | null;
  update_time: string;
  source: string;
  status: string;
}

export interface MarketBreadth {
  rising_count: number;
  falling_count: number;
  flat_count: number;
  total_count: number;
  rising_ratio?: number | null;
  falling_ratio?: number | null;
  source: string;
  status: string;
}

export interface MarketStatus {
  score: number;
  mood: "strong" | "neutral" | "weak" | "very_weak" | "unknown";
  mood_label: string;
  summary: string;
  recommended_total_position_pct: number;
  recommended_single_position_pct: number;
  indices: IndexQuote[];
  breadth?: MarketBreadth | null;
  risk_flags: string[];
  update_time: string;
  source: string;
}

export interface PlanTrigger {
  priority: "high" | "medium" | "low" | string;
  title: string;
  condition: string;
  action: string;
}

export interface TradePlan {
  version: string;
  plan_type: string;
  plan_label: string;
  stance: string;
  primary_action: string;
  current_price?: number | null;
  cost_price?: number | null;
  profit_pct?: number | null;
  current_position_value?: number | null;
  current_position_pct?: number | null;
  target_position_pct: number;
  max_position_pct: number;
  max_position_value: number;
  market_mood: string;
  market_mood_label: string;
  market_total_position_limit: number;
  market_single_position_limit: number;
  stop_loss_price?: number | null;
  take_profit_prices: number[];
  trailing_stop_price?: number | null;
  invalid_condition: string;
  entry_plan: string;
  hold_plan: string;
  add_position_condition: string;
  reduce_position_condition: string;
  take_profit_plan: string;
  stop_loss_plan: string;
  t_plan: string;
  no_trade_conditions: string[];
  trigger_cards: PlanTrigger[];
  risk_controls: string[];
  next_checkpoints: string[];
  position_warning?: string | null;
  full_position_allowed: boolean;
  full_position_requires_second_confirm: boolean;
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
  trade_plan: TradePlan;
  strategy_version: string;
  score_config_version: string;
  market_status?: MarketStatus | null;
  ai_commentary?: string | null;
}

export interface AnalyzeResponse {
  market: MarketStatus;
  positions: Diagnosis[];
  watchlist: Diagnosis[];
}

export interface CompareResponse {
  candidate: Diagnosis;
  holdings: Diagnosis[];
  weakest_holding?: Diagnosis | null;
  edge_gap: number;
  decision: string;
  market?: MarketStatus;
}

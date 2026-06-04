import type {
  AnalyzeResponse,
  CompareResponse,
  Diagnosis,
  DirectionPlan,
  MarketContext,
  MarketStatus,
  Position,
  SettingsStatus,
  TradeRecord,
  TradeRecordInput,
  TradeRecordResult,
  WatchlistItem
} from "./types";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
    ...options
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || response.statusText);
  }
  return response.json() as Promise<T>;
}

export const api = {
  settings: () => request<SettingsStatus>("/api/settings/status"),
  market: (forceRefresh = false) => request<MarketStatus>(`/api/market/status?force_refresh=${forceRefresh ? "true" : "false"}`),
  marketContext: (forceRefresh = false) =>
    request<MarketContext>("/api/market/context", {
      method: "POST",
      body: JSON.stringify({ force_refresh: forceRefresh })
    }),
  positions: () => request<Position[]>("/api/positions"),
  trades: (limit = 30) => request<TradeRecord[]>(`/api/trades?limit=${limit}`),
  watchlist: () => request<WatchlistItem[]>("/api/watchlist"),
  analyze: (includeAi: boolean) =>
    request<AnalyzeResponse>("/api/analyze", {
      method: "POST",
      body: JSON.stringify({ include_ai: includeAi })
    }),
  directionPlan: (includeAi: boolean) =>
    request<DirectionPlan>("/api/direction-plan", {
      method: "POST",
      body: JSON.stringify({ include_ai: includeAi })
    }),
  diagnose: (stockCode: string, includeAi: boolean) =>
    request<Diagnosis>("/api/diagnose", {
      method: "POST",
      body: JSON.stringify({ stock_code: stockCode, include_ai: includeAi })
    }),
  compare: (candidateCode: string, includeAi: boolean) =>
    request<CompareResponse>("/api/compare", {
      method: "POST",
      body: JSON.stringify({ candidate_code: candidateCode, include_ai: includeAi })
    }),
  addWatchlist: (payload: { stock_code: string; stock_name?: string; source_type: WatchlistItem["source_type"]; source_note?: string }) =>
    request<WatchlistItem>("/api/watchlist", {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  removeWatchlist: (stockCode: string) =>
    request<{ stock_code: string; stock_name: string; active: boolean }>(`/api/watchlist/${stockCode}`, {
      method: "DELETE"
    }),
  addPosition: (payload: { stock_code: string; stock_name?: string; cost_price: number; quantity: number; original_reason?: string }) =>
    request<Position>("/api/positions", {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  recordTrade: (payload: TradeRecordInput) =>
    request<TradeRecordResult>("/api/trades", {
      method: "POST",
      body: JSON.stringify(payload)
    })
};

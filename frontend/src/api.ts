import type {
  AnalyzeResponse,
  CompareResponse,
  Diagnosis,
  Position,
  SettingsStatus,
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
  positions: () => request<Position[]>("/api/positions"),
  watchlist: () => request<WatchlistItem[]>("/api/watchlist"),
  analyze: (includeAi: boolean) =>
    request<AnalyzeResponse>("/api/analyze", {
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
  addWatchlist: (payload: { stock_code: string; stock_name: string; source_type: WatchlistItem["source_type"]; source_note?: string }) =>
    request<WatchlistItem>("/api/watchlist", {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  addPosition: (payload: { stock_code: string; stock_name: string; cost_price: number; quantity: number; original_reason?: string }) =>
    request<Position>("/api/positions", {
      method: "POST",
      body: JSON.stringify(payload)
    })
};


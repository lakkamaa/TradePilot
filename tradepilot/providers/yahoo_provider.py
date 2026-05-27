from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pandas as pd

from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import MarketSnapshot
from tradepilot.providers.symbols import yahoo_symbol


class YahooProvider:
    source = "yahoo"

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        payload = self._chart(stock_code, range_value="3mo", interval="1d")
        quote = self._quote_from_payload(stock_code, stock_name, payload)
        history = self._history_from_payload(payload)
        return MarketSnapshot(quote=quote, history=history)

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        payload = self._chart(stock_code, range_value="1d", interval="1m")
        return self._quote_from_payload(stock_code, stock_name, payload)

    def get_daily_history(self, stock_code: str, days: int = 120) -> pd.DataFrame | None:
        payload = self._chart(stock_code, range_value="6mo", interval="1d")
        history = self._history_from_payload(payload)
        if history is None:
            return None
        return history.tail(days).reset_index(drop=True)

    def _chart(self, stock_code: str, range_value: str, interval: str) -> dict:
        symbol = yahoo_symbol(stock_code)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        response = httpx.get(
            url,
            params={"range": range_value, "interval": interval, "events": "history"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=8,
        )
        response.raise_for_status()
        chart = response.json().get("chart") or {}
        if chart.get("error"):
            raise RuntimeError(chart["error"])
        results = chart.get("result") or []
        if not results:
            raise RuntimeError("empty chart result")
        return results[0]

    def _quote_from_payload(self, stock_code: str, stock_name: str | None, payload: dict | None) -> MarketQuote:
        try:
            meta = (payload or {}).get("meta") or {}
            current_price = self._float(meta.get("regularMarketPrice"))
            previous_close = self._float(meta.get("previousClose") or meta.get("chartPreviousClose"))
            change = None
            pct_change = None
            if current_price is not None and previous_close:
                change = current_price - previous_close
                pct_change = change / previous_close * 100

            regular_market_time = meta.get("regularMarketTime")
            update_time = (
                datetime.fromtimestamp(int(regular_market_time), tz=timezone.utc).astimezone().replace(tzinfo=None)
                if regular_market_time
                else datetime.now()
            )
            return MarketQuote(
                stock_code=stock_code,
                stock_name=stock_name or meta.get("shortName") or meta.get("longName") or stock_code,
                current_price=current_price,
                change=change,
                pct_change=pct_change,
                high_price=self._float(meta.get("regularMarketDayHigh")),
                low_price=self._float(meta.get("regularMarketDayLow")),
                previous_close=previous_close,
                volume=self._float(meta.get("regularMarketVolume")),
                update_time=update_time,
                source=self.source,
                status="ok" if current_price is not None else "missing",
            )
        except Exception as exc:
            return MarketQuote(
                stock_code=stock_code,
                stock_name=stock_name or stock_code,
                update_time=datetime.now(),
                source=self.source,
                status=f"quote_error: {type(exc).__name__}",
            )

    def _history_from_payload(self, payload: dict | None) -> pd.DataFrame | None:
        try:
            timestamps = (payload or {}).get("timestamp") or []
            quote = (((payload or {}).get("indicators") or {}).get("quote") or [{}])[0]
            if not timestamps or not quote:
                return None
            frame = pd.DataFrame(
                {
                    "日期": [datetime.fromtimestamp(item).strftime("%Y-%m-%d") for item in timestamps],
                    "开盘": quote.get("open"),
                    "最高": quote.get("high"),
                    "最低": quote.get("low"),
                    "收盘": quote.get("close"),
                    "成交量": quote.get("volume"),
                }
            )
            for column in ["开盘", "最高", "最低", "收盘", "成交量"]:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
            frame = frame.dropna(subset=["收盘"])
            frame["昨收"] = frame["收盘"].shift(1)
            frame["涨跌额"] = frame["收盘"] - frame["昨收"]
            frame["涨跌幅"] = (frame["涨跌额"] / frame["昨收"] * 100).where(frame["昨收"] != 0)
            frame["振幅"] = ((frame["最高"] - frame["最低"]) / frame["昨收"] * 100).where(frame["昨收"] != 0)
            frame["成交额"] = frame["收盘"] * frame["成交量"]
            return frame.reset_index(drop=True)
        except Exception:
            return None

    def _float(self, value: object) -> float | None:
        try:
            if value in (None, "", "-"):
                return None
            if pd.isna(value):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

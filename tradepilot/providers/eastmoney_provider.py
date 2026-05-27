from __future__ import annotations

from datetime import datetime, timedelta

import httpx
import pandas as pd

from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import MarketSnapshot
from tradepilot.providers.symbols import eastmoney_secid


class EastmoneyProvider:
    source = "eastmoney_direct"

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        quote = self.get_quote(stock_code, stock_name)
        history = self.get_daily_history(stock_code)
        return MarketSnapshot(quote=quote, history=history)

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        url = "https://push2.eastmoney.com/api/qt/stock/get"
        params = {
            "secid": eastmoney_secid(stock_code),
            "ut": "fa5fd1943c7b386f172d6893dbfba10b",
            "fltt": "2",
            "invt": "2",
            "fields": "f43,f44,f45,f46,f47,f48,f57,f58,f60,f168,f169,f170",
        }
        try:
            response = httpx.get(url, params=params, timeout=8)
            response.raise_for_status()
            payload = response.json().get("data") or {}
            if not payload:
                return self._missing_quote(stock_code, stock_name)

            current_price = self._float(payload.get("f43"))
            previous_close = self._float(payload.get("f60"))
            change = self._float(payload.get("f169"))
            pct_change = self._float(payload.get("f170"))
            return MarketQuote(
                stock_code=stock_code,
                stock_name=str(payload.get("f58") or stock_name or stock_code),
                current_price=current_price,
                change=change,
                pct_change=pct_change,
                open_price=self._float(payload.get("f46")),
                high_price=self._float(payload.get("f44")),
                low_price=self._float(payload.get("f45")),
                previous_close=previous_close,
                volume=self._float(payload.get("f47")),
                amount=self._float(payload.get("f48")),
                turnover_rate=self._float(payload.get("f168")),
                update_time=datetime.now(),
                source=self.source,
                status="ok",
            )
        except Exception as exc:
            quote = self._missing_quote(stock_code, stock_name)
            quote.status = f"quote_error: {type(exc).__name__}"
            return quote

    def get_daily_history(self, stock_code: str, days: int = 120) -> pd.DataFrame | None:
        url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        params = {
            "secid": eastmoney_secid(stock_code),
            "ut": "fa5fd1943c7b386f172d6893dbfba10b",
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": "101",
            "fqt": "1",
            "beg": (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d"),
            "end": datetime.now().strftime("%Y%m%d"),
        }
        try:
            response = httpx.get(url, params=params, timeout=8)
            response.raise_for_status()
            klines = ((response.json().get("data") or {}).get("klines")) or []
            if not klines:
                return None
            rows = [item.split(",") for item in klines]
            frame = pd.DataFrame(
                rows,
                columns=["日期", "开盘", "收盘", "最高", "最低", "成交量", "成交额", "振幅", "涨跌幅", "涨跌额", "换手率"],
            )
            for column in ["开盘", "收盘", "最高", "最低", "成交量", "成交额", "振幅", "涨跌幅", "涨跌额", "换手率"]:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
            frame["昨收"] = frame["收盘"].shift(1)
            return frame.tail(days).reset_index(drop=True)
        except Exception:
            return None

    def _missing_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        return MarketQuote(
            stock_code=stock_code,
            stock_name=stock_name or stock_code,
            update_time=datetime.now(),
            source=self.source,
            status="missing",
        )

    def _float(self, value: object) -> float | None:
        try:
            if value in (None, "", "-"):
                return None
            if pd.isna(value):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None


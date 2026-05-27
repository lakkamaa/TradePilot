from __future__ import annotations

import json
from datetime import datetime

import httpx
import pandas as pd

from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import MarketSnapshot


class SinaProvider:
    source = "sina"

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        quote = self.get_quote(stock_code, stock_name)
        history = self.get_daily_history(stock_code)
        return MarketSnapshot(quote=quote, history=history)

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        symbol = self._symbol(stock_code)
        url = f"https://hq.sinajs.cn/list={symbol}"
        try:
            response = httpx.get(url, headers={"Referer": "https://finance.sina.com.cn"}, timeout=10)
            response.raise_for_status()
            text = response.content.decode("gbk", errors="ignore")
            payload = text.split('"', 2)[1]
            values = payload.split(",")
            if len(values) < 32 or not values[0]:
                return self._missing_quote(stock_code, stock_name)

            open_price = self._float(values[1])
            previous_close = self._float(values[2])
            current_price = self._float(values[3])
            change = None
            pct_change = None
            if current_price is not None and previous_close:
                change = current_price - previous_close
                pct_change = change / previous_close * 100

            return MarketQuote(
                stock_code=stock_code,
                stock_name=values[0] or stock_name or stock_code,
                current_price=current_price,
                change=change,
                pct_change=pct_change,
                open_price=open_price,
                high_price=self._float(values[4]),
                low_price=self._float(values[5]),
                previous_close=previous_close,
                volume=self._float(values[8]),
                amount=self._float(values[9]),
                update_time=datetime.now(),
                source=self.source,
                status="ok",
            )
        except Exception as exc:
            quote = self._missing_quote(stock_code, stock_name)
            quote.status = f"quote_error: {type(exc).__name__}"
            return quote

    def get_daily_history(self, stock_code: str, days: int = 120) -> pd.DataFrame | None:
        symbol = self._symbol(stock_code)
        url = (
            "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            f"CN_MarketData.getKLineData?symbol={symbol}&scale=240&ma=no&datalen={days}"
        )
        try:
            response = httpx.get(url, headers={"Referer": "https://finance.sina.com.cn"}, timeout=10)
            response.raise_for_status()
            raw = response.text
            data = json.loads(raw)
            if not data:
                return None
            frame = pd.DataFrame(data)
            frame = frame.rename(
                columns={
                    "day": "日期",
                    "open": "开盘",
                    "high": "最高",
                    "low": "最低",
                    "close": "收盘",
                    "volume": "成交量",
                }
            )
            for column in ["开盘", "最高", "最低", "收盘", "成交量"]:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
            frame["昨收"] = frame["收盘"].shift(1)
            frame["涨跌额"] = frame["收盘"] - frame["昨收"]
            frame["涨跌幅"] = (frame["涨跌额"] / frame["昨收"] * 100).where(frame["昨收"] != 0)
            frame["振幅"] = ((frame["最高"] - frame["最低"]) / frame["昨收"] * 100).where(frame["昨收"] != 0)
            frame["成交额"] = frame["收盘"] * frame["成交量"]
            return frame.tail(days).reset_index(drop=True)
        except Exception:
            return None

    def _symbol(self, stock_code: str) -> str:
        prefix = "sh" if stock_code.startswith(("6", "9")) else "sz"
        return f"{prefix}{stock_code}"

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
            if value in (None, ""):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None


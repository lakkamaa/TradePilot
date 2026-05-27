from __future__ import annotations

import json
from datetime import datetime

import httpx
import pandas as pd

from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import MarketSnapshot
from tradepilot.providers.symbols import tencent_symbol


class TencentProvider:
    source = "tencent"

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        quote = self.get_quote(stock_code, stock_name)
        history = self.get_daily_history(stock_code)
        return MarketSnapshot(quote=quote, history=history)

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        symbol = tencent_symbol(stock_code)
        try:
            response = httpx.get(
                f"https://qt.gtimg.cn/q={symbol}",
                headers={"Referer": "https://gu.qq.com/"},
                timeout=8,
            )
            response.raise_for_status()
            text = response.content.decode("gbk", errors="ignore")
            payload = text.split('="', 1)[1].rsplit('"', 1)[0]
            values = payload.split("~")
            if len(values) < 39:
                return self._missing_quote(stock_code, stock_name)

            return MarketQuote(
                stock_code=stock_code,
                stock_name=values[1] or stock_name or stock_code,
                current_price=self._float(values[3]),
                change=self._float(values[31]),
                pct_change=self._float(values[32]),
                open_price=self._float(values[5]),
                high_price=self._float(values[33]),
                low_price=self._float(values[34]),
                previous_close=self._float(values[4]),
                volume=self._float(values[36]),
                amount=self._amount(values[35], values[37]),
                turnover_rate=self._float(values[38]),
                update_time=self._parse_time(values[30]),
                source=self.source,
                status="ok",
            )
        except Exception as exc:
            quote = self._missing_quote(stock_code, stock_name)
            quote.status = f"quote_error: {type(exc).__name__}"
            return quote

    def get_daily_history(self, stock_code: str, days: int = 120) -> pd.DataFrame | None:
        symbol = tencent_symbol(stock_code)
        url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
        params = {"param": f"{symbol},day,,,{days},qfq"}
        try:
            response = httpx.get(url, headers={"Referer": "https://gu.qq.com/"}, params=params, timeout=8)
            response.raise_for_status()
            data = response.json().get("data", {}).get(symbol, {})
            rows = data.get("qfqday") or data.get("day") or []
            if not rows:
                return None
            frame = pd.DataFrame(rows, columns=["日期", "开盘", "收盘", "最高", "最低", "成交量"])
            for column in ["开盘", "收盘", "最高", "最低", "成交量"]:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
            frame["昨收"] = frame["收盘"].shift(1)
            frame["涨跌额"] = frame["收盘"] - frame["昨收"]
            frame["涨跌幅"] = (frame["涨跌额"] / frame["昨收"] * 100).where(frame["昨收"] != 0)
            frame["振幅"] = ((frame["最高"] - frame["最低"]) / frame["昨收"] * 100).where(frame["昨收"] != 0)
            frame["成交额"] = frame["收盘"] * frame["成交量"] * 100
            return frame.tail(days).reset_index(drop=True)
        except Exception:
            return None

    def _parse_time(self, value: str) -> datetime:
        try:
            return datetime.strptime(value, "%Y%m%d%H%M%S")
        except ValueError:
            return datetime.now()

    def _amount(self, packed_amount: str, amount_in_wan: str) -> float | None:
        parts = (packed_amount or "").split("/")
        if len(parts) >= 3:
            value = self._float(parts[2])
            if value is not None:
                return value
        value = self._float(amount_in_wan)
        return value * 10000 if value is not None else None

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
            return float(value)
        except (TypeError, ValueError):
            return None


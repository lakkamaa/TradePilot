from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from tradepilot.core.config import Settings
from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import MarketSnapshot


class TushareProvider:
    source = "tushare_daily"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._pro = None

    def available(self) -> bool:
        return self.settings.has_tushare

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        history = self.get_daily_history(stock_code)
        quote = self.get_quote(stock_code, stock_name, history)
        return MarketSnapshot(quote=quote, history=history)

    def get_quote(
        self,
        stock_code: str,
        stock_name: str | None = None,
        history: pd.DataFrame | None = None,
    ) -> MarketQuote:
        history = history if history is not None else self.get_daily_history(stock_code, days=5)
        if history is None or history.empty:
            return MarketQuote(
                stock_code=stock_code,
                stock_name=stock_name or stock_code,
                update_time=datetime.now(),
                source=self.source,
                status="missing",
            )

        latest = history.iloc[-1]
        return MarketQuote(
            stock_code=stock_code,
            stock_name=stock_name or stock_code,
            current_price=self._float(latest.get("收盘")),
            change=self._float(latest.get("涨跌额")),
            pct_change=self._float(latest.get("涨跌幅")),
            open_price=self._float(latest.get("开盘")),
            high_price=self._float(latest.get("最高")),
            low_price=self._float(latest.get("最低")),
            previous_close=self._float(latest.get("昨收")),
            volume=self._float(latest.get("成交量")),
            amount=self._float(latest.get("成交额")),
            update_time=datetime.now(),
            source=self.source,
            status="fallback_daily_not_realtime",
        )

    def get_daily_history(self, stock_code: str, days: int = 120) -> pd.DataFrame | None:
        if not self.available():
            return None
        try:
            pro = self._client()
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
            data = pro.daily(ts_code=self._ts_code(stock_code), start_date=start_date, end_date=end_date)
            if data is None or data.empty:
                return None
            data = data.sort_values("trade_date")
            data = data.rename(
                columns={
                    "trade_date": "日期",
                    "open": "开盘",
                    "high": "最高",
                    "low": "最低",
                    "close": "收盘",
                    "pre_close": "昨收",
                    "change": "涨跌额",
                    "pct_chg": "涨跌幅",
                    "vol": "成交量",
                    "amount": "成交额",
                }
            )
            if "振幅" not in data.columns:
                data["振幅"] = ((data["最高"] - data["最低"]) / data["昨收"] * 100).where(data["昨收"] != 0)
            return data.tail(days).reset_index(drop=True)
        except Exception:
            return None

    def _client(self):
        if self._pro is None:
            import tushare as ts

            self._pro = ts.pro_api(self.settings.tushare_token.get_secret_value())
        return self._pro

    def _ts_code(self, stock_code: str) -> str:
        if stock_code.startswith(("6", "9")):
            return f"{stock_code}.SH"
        if stock_code.startswith(("4", "8")):
            return f"{stock_code}.BJ"
        return f"{stock_code}.SZ"

    def _float(self, value: object) -> float | None:
        try:
            if pd.isna(value):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None


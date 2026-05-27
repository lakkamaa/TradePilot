from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import pandas as pd

from tradepilot.models import MarketQuote


@dataclass
class MarketSnapshot:
    quote: MarketQuote
    history: pd.DataFrame | None


class AkshareProvider:
    source = "akshare"

    def __init__(self, cache_seconds: int = 30) -> None:
        self.cache_seconds = cache_seconds
        self._spot_cache: pd.DataFrame | None = None
        self._spot_cache_time: datetime | None = None
        self._disabled_until: datetime | None = None

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        quote = self.get_quote(stock_code, stock_name)
        history = self.get_daily_history(stock_code)
        return MarketSnapshot(quote=quote, history=history)

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        if self._temporarily_disabled():
            quote = self._missing_quote(stock_code, stock_name)
            quote.status = "temporarily_disabled"
            return quote

        try:
            spot = self._get_spot()
            row = spot.loc[spot["代码"].astype(str).str.zfill(6) == stock_code].head(1)
            if row.empty:
                return self._missing_quote(stock_code, stock_name)

            item = row.iloc[0]
            return MarketQuote(
                stock_code=stock_code,
                stock_name=str(item.get("名称") or stock_name or stock_code),
                current_price=self._float(item.get("最新价")),
                change=self._float(item.get("涨跌额")),
                pct_change=self._float(item.get("涨跌幅")),
                open_price=self._float(item.get("今开")),
                high_price=self._float(item.get("最高")),
                low_price=self._float(item.get("最低")),
                previous_close=self._float(item.get("昨收")),
                volume=self._float(item.get("成交量")),
                amount=self._float(item.get("成交额")),
                turnover_rate=self._float(item.get("换手率")),
                update_time=datetime.now(),
                source=self.source,
            )
        except Exception as exc:
            self._disabled_until = datetime.now() + timedelta(seconds=60)
            quote = self._missing_quote(stock_code, stock_name)
            quote.status = f"quote_error: {type(exc).__name__}"
            return quote

    def get_quotes(self, stock_codes: list[str]) -> list[MarketQuote]:
        return [self.get_quote(code) for code in stock_codes]

    def get_daily_history(self, stock_code: str, days: int = 120) -> pd.DataFrame | None:
        if self._temporarily_disabled():
            return None

        try:
            import akshare as ak

            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=days * 2)).strftime("%Y%m%d")
            data = ak.stock_zh_a_hist(
                symbol=stock_code,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="qfq",
            )
            if data is None or data.empty:
                return None
            return data.tail(days).reset_index(drop=True)
        except Exception:
            self._disabled_until = datetime.now() + timedelta(seconds=60)
            return None

    def _get_spot(self) -> pd.DataFrame:
        now = datetime.now()
        if self._spot_cache is not None and self._spot_cache_time:
            if (now - self._spot_cache_time).total_seconds() < self.cache_seconds:
                return self._spot_cache

        import akshare as ak

        data = ak.stock_zh_a_spot_em()
        self._spot_cache = data
        self._spot_cache_time = now
        return data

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
            if pd.isna(value):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    def _temporarily_disabled(self) -> bool:
        return bool(self._disabled_until and datetime.now() < self._disabled_until)

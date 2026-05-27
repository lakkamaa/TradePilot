from __future__ import annotations

from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import AkshareProvider, MarketSnapshot
from tradepilot.providers.sina_provider import SinaProvider
from tradepilot.providers.tushare_provider import TushareProvider


class CompositeMarketProvider:
    def __init__(
        self,
        akshare_provider: AkshareProvider,
        sina_provider: SinaProvider,
        tushare_provider: TushareProvider,
    ) -> None:
        self.akshare_provider = akshare_provider
        self.sina_provider = sina_provider
        self.tushare_provider = tushare_provider

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        primary = self.akshare_provider.get_snapshot(stock_code, stock_name)
        if primary.quote.status == "ok" and primary.quote.current_price is not None:
            if primary.history is None:
                primary.history = self.tushare_provider.get_daily_history(stock_code)
            return primary

        secondary = self.sina_provider.get_snapshot(stock_code, stock_name)
        if secondary.quote.status == "ok" and secondary.quote.current_price is not None:
            secondary.quote.status = f"ok; akshare={primary.quote.status}"
            return secondary

        fallback = self.tushare_provider.get_snapshot(stock_code, stock_name)
        if fallback.quote.current_price is not None:
            fallback.quote.status = f"{fallback.quote.status}; akshare={primary.quote.status}"
            return fallback
        return primary

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        return self.get_snapshot(stock_code, stock_name).quote

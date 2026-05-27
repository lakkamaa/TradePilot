from __future__ import annotations

from typing import Protocol

from tradepilot.models import MarketQuote
from tradepilot.providers.akshare_provider import AkshareProvider, MarketSnapshot
from tradepilot.providers.eastmoney_provider import EastmoneyProvider
from tradepilot.providers.sina_provider import SinaProvider
from tradepilot.providers.tencent_provider import TencentProvider
from tradepilot.providers.tushare_provider import TushareProvider
from tradepilot.providers.yahoo_provider import YahooProvider


class MarketProvider(Protocol):
    source: str

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot: ...

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote: ...

    def get_daily_history(self, stock_code: str, days: int = 120): ...


class CompositeMarketProvider:
    def __init__(
        self,
        eastmoney_provider: EastmoneyProvider,
        tencent_provider: TencentProvider,
        sina_provider: SinaProvider,
        yahoo_provider: YahooProvider,
        akshare_provider: AkshareProvider,
        tushare_provider: TushareProvider,
    ) -> None:
        self.providers: list[MarketProvider] = [
            eastmoney_provider,
            tencent_provider,
            sina_provider,
            yahoo_provider,
            akshare_provider,
            tushare_provider,
        ]
        self.akshare_provider = akshare_provider

    def get_snapshot(self, stock_code: str, stock_name: str | None = None) -> MarketSnapshot:
        failures: list[str] = []
        first_snapshot: MarketSnapshot | None = None
        for provider in self.providers:
            snapshot = provider.get_snapshot(stock_code, stock_name)
            first_snapshot = first_snapshot or snapshot
            if snapshot.quote.current_price is None or snapshot.quote.status.startswith(("missing", "quote_error")):
                failures.append(f"{provider.source}={snapshot.quote.status}")
                continue

            if snapshot.history is None or snapshot.history.empty:
                snapshot.history = self._fallback_history(stock_code, provider.source)

            if failures:
                snapshot.quote.status = f"{snapshot.quote.status}; fallback_after={'; '.join(failures[:3])}"
            return snapshot

        if first_snapshot is not None:
            first_snapshot.quote.status = f"{first_snapshot.quote.status}; all_failed={'; '.join(failures[:3])}"
            return first_snapshot
        return self.akshare_provider.get_snapshot(stock_code, stock_name)

    def get_quote(self, stock_code: str, stock_name: str | None = None) -> MarketQuote:
        return self.get_snapshot(stock_code, stock_name).quote

    def _fallback_history(self, stock_code: str, used_source: str):
        for provider in self.providers:
            if provider.source == used_source:
                continue
            try:
                history = provider.get_daily_history(stock_code)
            except Exception:
                continue
            if history is not None and not history.empty:
                return history
        return None

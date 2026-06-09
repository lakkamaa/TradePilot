from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tradepilot.core.config import get_settings
from tradepilot.providers.akshare_provider import AkshareProvider
from tradepilot.providers.eastmoney_provider import EastmoneyProvider
from tradepilot.providers.sina_provider import SinaProvider
from tradepilot.providers.tencent_provider import TencentProvider
from tradepilot.providers.tushare_provider import TushareProvider
from tradepilot.providers.yahoo_provider import YahooProvider
from tradepilot.services.market import MarketService


@dataclass
class CheckResult:
    name: str
    ok: bool
    elapsed_ms: int
    detail: str


def run_check(name: str, fn: Callable[[], str]) -> CheckResult:
    started_at = time.perf_counter()
    try:
        detail = fn()
        ok = True
    except Exception as exc:
        detail = f"{type(exc).__name__}: {str(exc)[:240]}"
        ok = False
    elapsed_ms = int((time.perf_counter() - started_at) * 1000)
    return CheckResult(name=name, ok=ok, elapsed_ms=elapsed_ms, detail=detail)


def check_proxy_env() -> str:
    keys = [key for key in os.environ if "proxy" in key.lower()]
    if not keys:
        return "no proxy environment variables detected"
    return "proxy env keys: " + ", ".join(sorted(keys))


def check_eastmoney_http() -> str:
    url = "https://82.push2.eastmoney.com/api/qt/clist/get"
    params = {
        "pn": "1",
        "pz": "2",
        "po": "1",
        "np": "1",
        "ut": "bd1d9ddb04089700cf9c27f6f7426281",
        "fltt": "2",
        "invt": "2",
        "fid": "f12",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",
        "fields": "f12,f14,f2,f3",
    }
    with httpx.Client(timeout=10) as client:
        response = client.get(url, params=params)
        response.raise_for_status()
    return f"http {response.status_code}, bytes={len(response.content)}"


def check_akshare_spot(stock_code: str) -> str:
    import akshare as ak

    frame = ak.stock_zh_a_spot_em()
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    row = frame.loc[frame["代码"].astype(str).str.zfill(6) == stock_code]
    found = "found" if not row.empty else "not found"
    return f"rows={len(frame)}, target={found}"


def check_akshare_daily(stock_code: str) -> str:
    import akshare as ak

    end_date = datetime.now().strftime("%Y%m%d")
    start_date = (datetime.now() - timedelta(days=30)).strftime("%Y%m%d")
    frame = ak.stock_zh_a_hist(
        symbol=stock_code,
        period="daily",
        start_date=start_date,
        end_date=end_date,
        adjust="qfq",
    )
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    return f"rows={len(frame)}, columns={','.join(map(str, frame.columns[:8]))}"


def check_akshare_minute(stock_code: str) -> str:
    import akshare as ak

    today = datetime.now().strftime("%Y-%m-%d")
    start_date = f"{today} 09:30:00"
    end_date = f"{today} 15:00:00"
    frame = ak.stock_zh_a_hist_min_em(
        symbol=stock_code,
        period="5",
        start_date=start_date,
        end_date=end_date,
        adjust="",
    )
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    return f"rows={len(frame)}, columns={','.join(map(str, frame.columns[:8]))}"


def check_sina_quote(stock_code: str) -> str:
    quote = SinaProvider().get_quote(stock_code)
    if quote.current_price is None:
        raise RuntimeError(quote.status)
    return f"price={quote.current_price}, pct={quote.pct_change}, status={quote.status}"


def check_eastmoney_quote(stock_code: str) -> str:
    quote = EastmoneyProvider().get_quote(stock_code)
    if quote.current_price is None:
        raise RuntimeError(quote.status)
    return f"price={quote.current_price}, pct={quote.pct_change}, status={quote.status}"


def check_eastmoney_daily(stock_code: str) -> str:
    frame = EastmoneyProvider().get_daily_history(stock_code, days=20)
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    return f"rows={len(frame)}, latest_close={frame.iloc[-1]['收盘']}"


def check_tencent_quote(stock_code: str) -> str:
    quote = TencentProvider().get_quote(stock_code)
    if quote.current_price is None:
        raise RuntimeError(quote.status)
    return f"price={quote.current_price}, pct={quote.pct_change}, status={quote.status}"


def check_tencent_daily(stock_code: str) -> str:
    frame = TencentProvider().get_daily_history(stock_code, days=20)
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    return f"rows={len(frame)}, latest_close={frame.iloc[-1]['收盘']}"


def check_yahoo_quote(stock_code: str) -> str:
    quote = YahooProvider().get_quote(stock_code)
    if quote.current_price is None:
        raise RuntimeError(quote.status)
    return f"price={quote.current_price}, pct={quote.pct_change}, status={quote.status}"


def check_yahoo_daily(stock_code: str) -> str:
    frame = YahooProvider().get_daily_history(stock_code, days=20)
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    return f"rows={len(frame)}, latest_close={frame.iloc[-1]['收盘']}"


def check_sina_daily(stock_code: str) -> str:
    frame = SinaProvider().get_daily_history(stock_code, days=20)
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe")
    return f"rows={len(frame)}, latest_close={frame.iloc[-1]['收盘']}"


def check_tradepilot_provider(stock_code: str) -> str:
    from tradepilot.providers.composite_provider import CompositeMarketProvider

    snapshot = CompositeMarketProvider(
        EastmoneyProvider(),
        TencentProvider(),
        SinaProvider(),
        YahooProvider(),
        AkshareProvider(cache_seconds=30),
        TushareProvider(get_settings()),
    ).get_snapshot(stock_code)
    if snapshot.quote.current_price is None:
        raise RuntimeError(snapshot.quote.status)
    history_rows = len(snapshot.history) if snapshot.history is not None else 0
    return f"source={snapshot.quote.source}, price={snapshot.quote.current_price}, history_rows={history_rows}, status={snapshot.quote.status}"


def check_market_status() -> str:
    status = MarketService(cache_seconds=0).get_market_status(force_refresh=True)
    breadth = status.breadth
    breadth_text = "none"
    if breadth:
        breadth_text = f"{breadth.rising_count}/{breadth.falling_count}, {breadth.status}"
    return f"mood={status.mood_label}, score={status.score}, total_limit={status.recommended_total_position_pct}, breadth={breadth_text}"


def check_tushare_daily(stock_code: str) -> str:
    provider = TushareProvider(get_settings())
    if not provider.available():
        raise RuntimeError("TUSHARE_TOKEN not configured")
    frame = provider.get_daily_history(stock_code, days=20)
    if frame is None or frame.empty:
        raise RuntimeError("empty dataframe or no permission")
    return f"rows={len(frame)}, latest_close={frame.iloc[-1]['收盘']}"


def print_result(result: CheckResult) -> None:
    status = "OK" if result.ok else "FAIL"
    print(f"[{status}] {result.name} ({result.elapsed_ms} ms)")
    print(f"       {result.detail}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check TradePilot data source connectivity.")
    parser.add_argument("--stock", default="600000", help="6-digit A-share stock code, default: 600000")
    args = parser.parse_args()

    checks: list[tuple[str, Callable[[], str]]] = [
        ("environment proxy keys", check_proxy_env),
        ("eastmoney direct http", check_eastmoney_http),
        ("eastmoney quote direct", lambda: check_eastmoney_quote(args.stock)),
        ("eastmoney daily direct", lambda: check_eastmoney_daily(args.stock)),
        ("tencent quote", lambda: check_tencent_quote(args.stock)),
        ("tencent daily", lambda: check_tencent_daily(args.stock)),
        ("yahoo quote", lambda: check_yahoo_quote(args.stock)),
        ("yahoo daily", lambda: check_yahoo_daily(args.stock)),
        ("akshare spot eastmoney", lambda: check_akshare_spot(args.stock)),
        ("akshare daily eastmoney", lambda: check_akshare_daily(args.stock)),
        ("akshare minute eastmoney", lambda: check_akshare_minute(args.stock)),
        ("sina quote fallback", lambda: check_sina_quote(args.stock)),
        ("sina daily fallback", lambda: check_sina_daily(args.stock)),
        ("tradepilot provider path", lambda: check_tradepilot_provider(args.stock)),
        ("tradepilot market status", check_market_status),
        ("tushare daily permission", lambda: check_tushare_daily(args.stock)),
    ]

    results = [run_check(name, fn) for name, fn in checks]
    for result in results:
        print_result(result)

    failed = [result for result in results if not result.ok]
    print()
    print(f"summary: {len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        print("failed checks: " + ", ".join(result.name for result in failed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

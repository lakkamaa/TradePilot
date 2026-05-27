from __future__ import annotations

from datetime import datetime, timedelta

import requests

from tradepilot.models import IndexQuote, MarketBreadth, MarketStatus


class MarketService:
    def __init__(self, cache_seconds: int = 60) -> None:
        self.cache_seconds = cache_seconds
        self._cache: MarketStatus | None = None
        self._cache_time: datetime | None = None

    def get_market_status(self, force_refresh: bool = False) -> MarketStatus:
        now = datetime.now()
        if not force_refresh and self._cache and self._cache_time:
            if (now - self._cache_time).total_seconds() <= self.cache_seconds:
                return self._cache

        indices = self._get_indices()
        breadth = self._get_breadth()
        status = self._score_market(indices, breadth)
        self._cache = status
        self._cache_time = now
        return status

    def _get_indices(self) -> list[IndexQuote]:
        symbols = [
            ("sh000001", "上证指数"),
            ("sz399001", "深证成指"),
            ("sz399006", "创业板指"),
            ("sh000688", "科创50"),
            ("sh000300", "沪深300"),
            ("sh000852", "中证1000"),
        ]
        joined = ",".join(symbol for symbol, _ in symbols)
        try:
            response = requests.get(
                f"https://qt.gtimg.cn/q={joined}",
                headers={"Referer": "https://gu.qq.com/", "User-Agent": "Mozilla/5.0"},
                timeout=8,
            )
            response.raise_for_status()
            text = response.content.decode("gbk", errors="ignore")
            rows = [item for item in text.split(";") if "=\"" in item]
            result: list[IndexQuote] = []
            fallback_names = {symbol[-6:]: name for symbol, name in symbols}
            for row in rows:
                payload = row.split('="', 1)[1].rsplit('"', 1)[0]
                values = payload.split("~")
                if len(values) < 35:
                    continue
                code = values[2]
                result.append(
                    IndexQuote(
                        code=code,
                        name=values[1] or fallback_names.get(code, code),
                        current_price=self._float(values[3]),
                        change=self._float(values[31]),
                        pct_change=self._float(values[32]),
                        update_time=self._parse_time(values[30]),
                        source="tencent_index",
                    )
                )
            return result
        except Exception as exc:
            return [
                IndexQuote(
                    code=symbol[-6:],
                    name=name,
                    update_time=datetime.now(),
                    source="tencent_index",
                    status=f"quote_error: {type(exc).__name__}",
                )
                for symbol, name in symbols
            ]

    def _get_breadth(self) -> MarketBreadth:
        for page_size in (1000, 500, 200, 100):
            breadth = self._get_breadth_page(page_size)
            if breadth.total_count:
                return breadth
        return MarketBreadth(source="eastmoney_breadth", status="breadth_error: unavailable")

    def _get_breadth_page(self, page_size: int) -> MarketBreadth:
        params = {
            "pn": "1",
            "pz": str(page_size),
            "po": "1",
            "np": "1",
            "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            "fltt": "2",
            "invt": "2",
            "fid": "f12",
            "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",
            "fields": "f12,f14,f2,f3",
        }
        last_error = "unknown"
        for host in ("https://82.push2.eastmoney.com", "https://push2.eastmoney.com"):
            try:
                response = requests.get(
                    f"{host}/api/qt/clist/get",
                    params=params,
                    headers={"Referer": "https://quote.eastmoney.com/", "User-Agent": "Mozilla/5.0"},
                    timeout=8,
                )
                response.raise_for_status()
                data = response.json().get("data") or {}
                diff = data.get("diff") or []
                rising = 0
                falling = 0
                flat = 0
                for item in diff:
                    pct = self._float(item.get("f3"))
                    if pct is None:
                        continue
                    if pct > 0:
                        rising += 1
                    elif pct < 0:
                        falling += 1
                    else:
                        flat += 1
                total = rising + falling + flat
                market_total = data.get("total")
                return MarketBreadth(
                    rising_count=rising,
                    falling_count=falling,
                    flat_count=flat,
                    total_count=total,
                    rising_ratio=(rising / total) if total else None,
                    falling_ratio=(falling / total) if total else None,
                    source="eastmoney_breadth",
                    status=f"sampled_{total}_of_{market_total or 'unknown'}",
                )
            except Exception as exc:
                last_error = type(exc).__name__
        return MarketBreadth(source="eastmoney_breadth", status=f"breadth_error: {last_error}")

    def _score_market(self, indices: list[IndexQuote], breadth: MarketBreadth) -> MarketStatus:
        score = 50
        risk_flags: list[str] = []
        valid_indices = [item for item in indices if item.pct_change is not None]

        if valid_indices:
            avg_pct = sum(item.pct_change or 0 for item in valid_indices) / len(valid_indices)
            if avg_pct >= 1:
                score += 18
            elif avg_pct >= 0.3:
                score += 10
            elif avg_pct <= -1:
                score -= 18
                risk_flags.append("INDEX_WEAK")
            elif avg_pct <= -0.3:
                score -= 10

            weak_count = sum(1 for item in valid_indices if (item.pct_change or 0) < -0.5)
            strong_count = sum(1 for item in valid_indices if (item.pct_change or 0) > 0.5)
            if weak_count >= 4:
                score -= 12
                risk_flags.append("BROAD_INDEX_PRESSURE")
            if strong_count >= 4:
                score += 10

        if breadth.total_count:
            rising_ratio = breadth.rising_ratio or 0
            falling_ratio = breadth.falling_ratio or 0
            if rising_ratio >= 0.65:
                score += 18
            elif rising_ratio >= 0.52:
                score += 8
            if falling_ratio >= 0.65:
                score -= 20
                risk_flags.append("MARKET_BREADTH_WEAK")
            elif falling_ratio >= 0.55:
                score -= 10
        else:
            risk_flags.append("BREADTH_MISSING")

        score = max(0, min(100, round(score)))
        if score >= 72:
            mood = "strong"
            mood_label = "强势"
            total_pct = 1.0
            single_pct = 1.0
            summary = "市场环境偏强，可以积极但仍需按个股预案执行。"
        elif score >= 50:
            mood = "neutral"
            mood_label = "中性"
            total_pct = 0.8
            single_pct = 0.5
            summary = "市场环境中性，适合精选个股，不建议无理由满仓换股。"
        elif score >= 32:
            mood = "weak"
            mood_label = "弱势"
            total_pct = 0.6
            single_pct = 0.3
            summary = "市场环境偏弱，应控制总仓位，优先处理持仓风险。"
        else:
            mood = "very_weak"
            mood_label = "极弱"
            total_pct = 0.4
            single_pct = 0.2
            summary = "市场环境很弱，不适合主动重仓进攻。"

        return MarketStatus(
            score=score,
            mood=mood,
            mood_label=mood_label,
            summary=summary,
            recommended_total_position_pct=total_pct,
            recommended_single_position_pct=single_pct,
            indices=indices,
            breadth=breadth,
            risk_flags=risk_flags,
            update_time=datetime.now(),
            source="tencent_index+eastmoney_breadth",
        )

    def _parse_time(self, value: str) -> datetime:
        try:
            return datetime.strptime(value, "%Y%m%d%H%M%S")
        except ValueError:
            return datetime.now()

    def _float(self, value: object) -> float | None:
        try:
            if value in (None, "", "-"):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

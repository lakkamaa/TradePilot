from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
from typing import Any

import akshare as ak
import pandas as pd

from tradepilot.services.theme_cycle import NAME_THEME_KEYWORDS, STOCK_THEMES


STYLE_BOARD_QUERIES: dict[str, list[str]] = {
    "growth": ["半导体", "元件", "消费电子", "软件开发", "通信设备", "自动化设备"],
    "cyclical": ["房地产", "工业金属", "小金属", "能源金属", "化学制品", "煤炭开采加工"],
    "defensive": ["银行", "保险", "电力", "中药", "白酒", "证券"],
}

STYLE_LABELS = {
    "growth": "成长/科技",
    "cyclical": "周期/政策",
    "defensive": "防守/低波动",
}

BUSINESS_THEME_KEYWORDS: list[tuple[str, list[str]]] = [
    ("覆铜板", ["覆铜板", "PCB 上游", "电子材料"]),
    ("PCB", ["PCB 上游", "电子材料"]),
    ("环氧树脂", ["电子材料", "化工材料"]),
    ("房地产", ["房地产"]),
    ("物业", ["房地产", "物业管理"]),
    ("银行", ["银行", "高股息"]),
    ("铜加工", ["有色金属", "铜加工"]),
    ("铜材", ["有色金属", "铜加工"]),
    ("铜箔", ["电子材料", "铜箔"]),
    ("铝", ["有色金属", "铝"]),
    ("机器人", ["机器人", "工业自动化"]),
    ("伺服", ["机器人", "工业自动化"]),
    ("光学", ["光学光电子"]),
    ("声学", ["消费电子", "声学器件"]),
    ("汽车零部件", ["汽车零部件"]),
    ("锂电", ["锂电材料"]),
    ("偏光片", ["偏光片", "消费电子"]),
    ("电容", ["电子材料", "电容薄膜"]),
]


class MarketContextService:
    def __init__(self, cache_seconds: int = 900) -> None:
        self.cache_seconds = cache_seconds
        self._base_cache: dict[str, Any] | None = None
        self._base_cache_time: datetime | None = None
        self._industry_names_cache: list[str] | None = None
        self._stock_cache: dict[str, tuple[datetime, dict[str, Any]]] = {}

    def get_market_context(
        self,
        force_refresh: bool = False,
        stock_universe: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        base = self._get_base_context(force_refresh=force_refresh)
        context = dict(base)
        stock_universe = stock_universe or {}
        context["stock_contexts"] = {
            code: self.get_stock_context(code, name)
            for code, name in stock_universe.items()
        }
        return context

    def get_cached_base_context(self) -> dict[str, Any] | None:
        if self._base_cache is None or self._base_cache_time is None:
            return None
        if (datetime.now() - self._base_cache_time).total_seconds() > self.cache_seconds:
            return None
        return self._base_cache

    def get_stock_context(self, stock_code: str, stock_name: str | None = None) -> dict[str, Any]:
        now = datetime.now()
        cached = self._stock_cache.get(stock_code)
        if cached and (now - cached[0]).total_seconds() <= self.cache_seconds * 4:
            return cached[1]

        themes = self._static_themes(stock_code, stock_name or stock_code)
        industry = self._cninfo_industry(stock_code)
        business_themes = self._business_themes(stock_code)
        for item in business_themes:
            if item not in themes:
                themes.append(item)

        ths_industry = self._resolve_industry_board(
            str(industry.get("level4") or industry.get("level3") or industry.get("level2") or "")
        )
        if not ths_industry:
            ths_industry = self._resolve_industry_board(stock_name or "")

        context = {
            "stock_code": stock_code,
            "stock_name": stock_name or stock_code,
            "industry": industry,
            "ths_industry": ths_industry,
            "concepts": themes or ["未识别"],
            "primary_concept": (themes or ["未识别"])[0],
            "reliability": {
                "industry": "high" if industry.get("source") == "cninfo" else "low",
                "ths_industry": "high" if ths_industry else "missing",
                "concepts": "medium" if themes and themes != ["未识别"] else "low",
            },
            "source_notes": [
                "行业优先使用巨潮行业变更记录。",
                "同花顺行业用于匹配板块指数和市场风格。",
                "概念标签来自内置映射、股票名称和主营业务关键词，暂不等同于官方概念成分股。",
            ],
        }
        self._stock_cache[stock_code] = (now, context)
        return context

    def _get_base_context(self, force_refresh: bool = False) -> dict[str, Any]:
        now = datetime.now()
        if (
            not force_refresh
            and self._base_cache is not None
            and self._base_cache_time is not None
            and (now - self._base_cache_time).total_seconds() <= self.cache_seconds
        ):
            return self._base_cache

        boards = self._collect_style_boards()
        style_scores = self._style_scores(boards)
        leading_boards = sorted([item for item in boards if item["status"] == "ok"], key=lambda row: row["score"], reverse=True)[:8]
        lagging_boards = sorted([item for item in boards if item["status"] == "ok"], key=lambda row: row["score"])[:6]
        dominant_style = max(style_scores, key=lambda key: style_scores[key]["score"]) if style_scores else "unknown"

        context = {
            "update_time": now.isoformat(),
            "source": "ths_industry_index+cninfo_industry+static_concept_keywords",
            "reliability": {
                "industry_board_strength": "medium_high",
                "stock_industry": "high",
                "stock_concepts": "medium",
                "news": "not_connected",
            },
            "headline": self._headline(dominant_style, style_scores, leading_boards),
            "dominant_style": dominant_style,
            "dominant_style_label": STYLE_LABELS.get(dominant_style, "方向不明"),
            "style_scores": style_scores,
            "leading_boards": leading_boards,
            "lagging_boards": lagging_boards,
            "board_count": len([item for item in boards if item["status"] == "ok"]),
            "failed_boards": [item for item in boards if item["status"] != "ok"],
            "context_notes": [
                "市场上下文基于同花顺行业指数近期强弱，不依赖全网消息流。",
                "概念归属当前仍是辅助层，不能替代行情和交易预案。",
            ],
        }
        self._base_cache = context
        self._base_cache_time = now
        return context

    def _collect_style_boards(self) -> list[dict[str, Any]]:
        tasks: list[tuple[str, str]] = []
        for style, queries in STYLE_BOARD_QUERIES.items():
            for query in queries:
                board_name = self._resolve_industry_board(query)
                if board_name:
                    tasks.append((style, board_name))

        seen: set[tuple[str, str]] = set()
        unique_tasks: list[tuple[str, str]] = []
        for item in tasks:
            if item not in seen:
                unique_tasks.append(item)
                seen.add(item)

        results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=4) as executor:
            future_map = {
                executor.submit(self._board_snapshot, style, board_name): (style, board_name)
                for style, board_name in unique_tasks
            }
            for future in as_completed(future_map):
                style, board_name = future_map[future]
                try:
                    results.append(future.result())
                except Exception as exc:
                    results.append(
                        {
                            "name": board_name,
                            "style": style,
                            "style_label": STYLE_LABELS.get(style, style),
                            "status": f"error:{type(exc).__name__}",
                            "score": 0,
                        }
                    )
        return results

    def _board_snapshot(self, style: str, board_name: str) -> dict[str, Any]:
        end = datetime.now()
        start = end - timedelta(days=100)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            frame = ak.stock_board_industry_index_ths(
                symbol=board_name,
                start_date=start.strftime("%Y%m%d"),
                end_date=end.strftime("%Y%m%d"),
            )
        data = self._normalize_board_history(frame)
        if data.empty or len(data) < 6:
            return {
                "name": board_name,
                "style": style,
                "style_label": STYLE_LABELS.get(style, style),
                "status": "history_missing",
                "score": 0,
            }

        close = data["close"].dropna()
        volume = data["volume"].dropna()
        latest = float(close.iloc[-1])
        ret1 = self._return(close, 1, latest)
        ret5 = self._return(close, 5, latest)
        ret20 = self._return(close, 20, latest)
        ma5 = self._mean(close.tail(5))
        ma20 = self._mean(close.tail(20))
        volume_ratio = None
        if len(volume) >= 6:
            recent = float(volume.iloc[-1])
            avg5 = self._mean(volume.tail(6).head(5))
            if avg5:
                volume_ratio = recent / avg5

        score = 50
        score += (ret1 or 0) * 3.0
        score += (ret5 or 0) * 1.8
        score += (ret20 or 0) * 0.65
        if ma5 and latest > ma5:
            score += 5
        if ma20 and latest > ma20:
            score += 7
        if volume_ratio and 1.05 <= volume_ratio <= 2.2 and (ret1 or 0) > 0:
            score += 5
        elif volume_ratio and volume_ratio > 2.5 and (ret1 or 0) < 0:
            score -= 5

        return {
            "name": board_name,
            "style": style,
            "style_label": STYLE_LABELS.get(style, style),
            "status": "ok",
            "score": round(max(0, min(100, score)), 1),
            "ret1": self._round(ret1),
            "ret5": self._round(ret5),
            "ret20": self._round(ret20),
            "volume_ratio5": self._round(volume_ratio),
            "above_ma5": bool(ma5 and latest > ma5),
            "above_ma20": bool(ma20 and latest > ma20),
            "latest": round(latest, 2),
        }

    def _style_scores(self, boards: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        output: dict[str, dict[str, Any]] = {}
        for style in STYLE_BOARD_QUERIES:
            items = [item for item in boards if item.get("style") == style and item.get("status") == "ok"]
            if not items:
                output[style] = {
                    "label": STYLE_LABELS.get(style, style),
                    "score": 0,
                    "count": 0,
                    "leaders": [],
                }
                continue
            score = sum(float(item.get("score") or 0) for item in items) / len(items)
            output[style] = {
                "label": STYLE_LABELS.get(style, style),
                "score": round(score, 1),
                "count": len(items),
                "leaders": [item["name"] for item in sorted(items, key=lambda row: row["score"], reverse=True)[:3]],
            }
        return output

    def _headline(
        self,
        dominant_style: str,
        style_scores: dict[str, dict[str, Any]],
        leading_boards: list[dict[str, Any]],
    ) -> str:
        label = STYLE_LABELS.get(dominant_style, "方向不明")
        score = (style_scores.get(dominant_style) or {}).get("score")
        leader_names = "、".join(item["name"] for item in leading_boards[:3]) or "暂无"
        if dominant_style == "defensive":
            return f"当前市场上下文偏防守，{leader_names} 相对靠前；高波动题材需要更严格的买点确认。"
        if dominant_style == "growth":
            return f"当前成长/科技方向相对占优，{leader_names} 领先；可优先找顺方向但不过热的个股。"
        if dominant_style == "cyclical":
            return f"当前周期/政策弹性方向更活跃，{leader_names} 领先；注意热点持续性和冲高回落。"
        return f"当前风格强弱不清，样本风格得分 {score or '-'}，先降低交易冲动。"

    def _normalize_board_history(self, frame: pd.DataFrame) -> pd.DataFrame:
        if frame is None or frame.empty or frame.shape[1] < 7:
            return pd.DataFrame()
        data = pd.DataFrame(
            {
                "date": frame.iloc[:, 0],
                "open": pd.to_numeric(frame.iloc[:, 1], errors="coerce"),
                "high": pd.to_numeric(frame.iloc[:, 2], errors="coerce"),
                "low": pd.to_numeric(frame.iloc[:, 3], errors="coerce"),
                "close": pd.to_numeric(frame.iloc[:, 4], errors="coerce"),
                "volume": pd.to_numeric(frame.iloc[:, 5], errors="coerce"),
                "amount": pd.to_numeric(frame.iloc[:, 6], errors="coerce"),
            }
        )
        return data.dropna(subset=["close"]).reset_index(drop=True)

    def _cninfo_industry(self, stock_code: str) -> dict[str, Any]:
        try:
            frame = ak.stock_industry_change_cninfo(
                symbol=stock_code,
                start_date="20100101",
                end_date=datetime.now().strftime("%Y%m%d"),
            )
            if frame is None or frame.empty:
                return {"source": "cninfo", "status": "empty"}
            data = frame.copy()
            data["变更日期"] = pd.to_datetime(data["变更日期"], errors="coerce")
            cninfo = data[data["分类标准"].astype(str).str.contains("巨潮", na=False)]
            row = (cninfo if not cninfo.empty else data).sort_values("变更日期").iloc[-1]
            return {
                "source": "cninfo",
                "status": "ok",
                "standard": self._str(row.get("分类标准")),
                "code": self._str(row.get("行业编码")),
                "level1": self._str(row.get("行业门类")),
                "level2": self._str(row.get("行业次类")),
                "level3": self._str(row.get("行业大类")),
                "level4": self._str(row.get("行业中类")),
                "change_date": self._str(row.get("变更日期"))[:10],
            }
        except Exception as exc:
            return {"source": "cninfo", "status": f"error:{type(exc).__name__}"}

    def _business_themes(self, stock_code: str) -> list[str]:
        try:
            frame = ak.stock_zyjs_ths(symbol=stock_code)
            if frame is None or frame.empty:
                return []
            text = " ".join(str(value) for value in frame.iloc[0].tolist())
            themes: list[str] = []
            for keyword, values in BUSINESS_THEME_KEYWORDS:
                if keyword in text:
                    themes.extend(values)
            return self._dedupe(themes)
        except Exception:
            return []

    def _static_themes(self, stock_code: str, stock_name: str) -> list[str]:
        themes = list(STOCK_THEMES.get(stock_code, []))
        for keyword, inferred in NAME_THEME_KEYWORDS:
            if keyword in stock_name:
                themes.extend(inferred)
        return self._dedupe(themes)

    def _resolve_industry_board(self, query: str) -> str | None:
        if not query:
            return None
        names = self._industry_names()
        if query in names:
            return query
        for name in names:
            if query and (query in name or name in query):
                return name
        compact_query = query.replace("行业", "").replace("制造业", "").replace("服务", "")
        for name in names:
            if compact_query and (compact_query in name or name in compact_query):
                return name
        return None

    def _industry_names(self) -> list[str]:
        if self._industry_names_cache is not None:
            return self._industry_names_cache
        try:
            frame = ak.stock_board_industry_name_ths()
            self._industry_names_cache = [str(value) for value in frame["name"].dropna().tolist()]
        except Exception:
            self._industry_names_cache = []
        return self._industry_names_cache

    def _return(self, close: pd.Series, days: int, latest: float | None) -> float | None:
        values = close.dropna()
        if latest is None or len(values) <= days:
            return None
        base = float(values.iloc[-days - 1])
        if base == 0:
            return None
        return (latest - base) / base * 100

    def _mean(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.mean()) if len(values) else None

    def _round(self, value: float | None) -> float | None:
        return round(value, 2) if value is not None else None

    def _str(self, value: object) -> str | None:
        if value is None or pd.isna(value):
            return None
        return str(value)

    def _dedupe(self, items: list[str]) -> list[str]:
        seen: set[str] = set()
        output: list[str] = []
        for item in items:
            if item and item not in seen:
                output.append(item)
                seen.add(item)
        return output

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import pandas as pd

from tradepilot.models import Diagnosis, MarketQuote, MarketStatus


STOCK_THEMES: dict[str, list[str]] = {
    "603002": ["电子材料", "覆铜板", "PCB 上游"],
    "002952": ["光电显示", "消费电子"],
    "601137": ["有色金属", "新材料"],
    "002747": ["机器人", "工业自动化"],
    "600503": ["房地产", "资产重估"],
    "002655": ["消费电子", "声学器件"],
    "002273": ["光学光电子", "消费电子", "智能驾驶"],
    "000887": ["汽车零部件", "机器人"],
    "600237": ["电子材料", "电容薄膜"],
    "600884": ["锂电材料", "偏光片"],
    "601988": ["银行", "高股息"],
    "600888": ["有色金属", "铝", "新疆"],
    "002171": ["有色金属", "铜加工", "新材料"],
}

NAME_THEME_KEYWORDS: list[tuple[str, list[str]]] = [
    ("地产", ["房地产"]),
    ("置业", ["房地产"]),
    ("金属", ["有色金属"]),
    ("铜", ["有色金属", "铜加工"]),
    ("铝", ["有色金属", "铝"]),
    ("电力", ["电力"]),
    ("能源", ["能源"]),
    ("银行", ["银行", "高股息"]),
    ("光电", ["光学光电子"]),
    ("电子", ["电子材料"]),
    ("机器人", ["机器人"]),
    ("新材", ["新材料"]),
]


@dataclass
class ThemeIndicators:
    ret5: float | None = None
    ret10: float | None = None
    ret20: float | None = None
    ret60: float | None = None
    ma5: float | None = None
    ma10: float | None = None
    ma20: float | None = None
    ma60: float | None = None
    volume_ratio5: float | None = None
    avg_amplitude20: float | None = None
    above_ma5: bool | None = None
    above_ma20: bool | None = None
    ma_alignment: str = "unknown"


class ThemeCycleAnalyzer:
    def analyze(
        self,
        stock_code: str,
        stock_name: str,
        quote: MarketQuote,
        history: pd.DataFrame | None,
        market_status: MarketStatus,
        stock_context: dict[str, Any] | None = None,
        market_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        themes = self._themes(stock_code, stock_name, stock_context)
        indicators = self._indicators(quote.current_price, history)
        cycle_stage, stage_label = self._cycle_stage(indicators)
        horizon, horizon_label = self._horizon(indicators, cycle_stage)
        relation, relation_label = self._direction_relation(indicators, quote, market_status)
        sustainability_score = self._sustainability_score(
            indicators,
            quote,
            market_status,
            cycle_stage,
            market_context,
        )
        sustainability_label = self._sustainability_label(sustainability_score)

        evidence = self._evidence(indicators, quote, market_status, relation_label)
        risks = self._risks(indicators, quote, market_status, cycle_stage)

        return {
            "themes": themes,
            "primary_theme": themes[0] if themes else "未识别",
            "cycle_stage": cycle_stage,
            "cycle_stage_label": stage_label,
            "cycle_horizon": horizon,
            "cycle_horizon_label": horizon_label,
            "direction_relation": relation,
            "direction_relation_label": relation_label,
            "sustainability_score": sustainability_score,
            "sustainability_label": sustainability_label,
            "theme_temperature": self._theme_temperature(indicators, quote),
            "operation_bias": self._operation_bias(cycle_stage, sustainability_score, market_status),
            "message_assessment": self._message_assessment(themes, cycle_stage),
            "stock_context_source": self._stock_context_source(stock_context),
            "market_context_signal": self._market_context_signal(market_context, themes),
            "indicators": {
                "ret5": self._round(indicators.ret5),
                "ret10": self._round(indicators.ret10),
                "ret20": self._round(indicators.ret20),
                "ret60": self._round(indicators.ret60),
                "volume_ratio5": self._round(indicators.volume_ratio5),
                "avg_amplitude20": self._round(indicators.avg_amplitude20),
                "ma_alignment": indicators.ma_alignment,
            },
            "evidence": evidence,
            "risks": risks,
        }

    def build_overview(self, diagnoses: list[Diagnosis]) -> list[dict[str, Any]]:
        buckets: dict[str, list[Diagnosis]] = {}
        for item in diagnoses:
            theme = ((item.theme_analysis or {}).get("primary_theme")) or "未识别"
            buckets.setdefault(str(theme), []).append(item)

        overview: list[dict[str, Any]] = []
        for theme, items in buckets.items():
            scored = [
                (
                    item,
                    int((item.theme_analysis or {}).get("sustainability_score") or 0),
                    item.opportunity_score - item.risk_score,
                )
                for item in items
            ]
            avg_sustainability = round(sum(item[1] for item in scored) / len(scored), 1)
            avg_edge = round(sum(item[2] for item in scored) / len(scored), 1)
            leader = max(scored, key=lambda row: (row[1], row[2]))[0]
            overview.append(
                {
                    "theme": theme,
                    "count": len(items),
                    "avg_sustainability": avg_sustainability,
                    "avg_edge": avg_edge,
                    "leader_stock": leader.stock_name,
                    "leader_code": leader.stock_code,
                    "stage_label": (leader.theme_analysis or {}).get("cycle_stage_label", "-"),
                    "bias": self._theme_bias(avg_sustainability, avg_edge),
                }
            )

        overview.sort(key=lambda item: (item["avg_sustainability"], item["avg_edge"]), reverse=True)
        return overview

    def _themes(
        self,
        stock_code: str,
        stock_name: str,
        stock_context: dict[str, Any] | None = None,
    ) -> list[str]:
        context_concepts = list((stock_context or {}).get("concepts") or [])
        themes = list(context_concepts or STOCK_THEMES.get(stock_code, []))
        for keyword, inferred in NAME_THEME_KEYWORDS:
            if keyword in stock_name:
                themes.extend(inferred)
        ths_industry = (stock_context or {}).get("ths_industry")
        industry = (stock_context or {}).get("industry") or {}
        for item in [ths_industry, industry.get("level4"), industry.get("level3")]:
            if item and item not in themes:
                themes.append(str(item))
        output: list[str] = []
        for item in themes:
            if item not in output:
                output.append(item)
        return output or ["未识别"]

    def _indicators(self, current_price: float | None, history: pd.DataFrame | None) -> ThemeIndicators:
        if history is None or history.empty or "收盘" not in history.columns:
            return ThemeIndicators()

        data = history.copy()
        close = pd.to_numeric(data["收盘"], errors="coerce").dropna()
        if close.empty:
            return ThemeIndicators()

        latest = current_price or float(close.iloc[-1])
        volume = pd.to_numeric(data.get("成交量"), errors="coerce").dropna() if "成交量" in data else pd.Series(dtype=float)
        amplitude = pd.to_numeric(data.get("振幅"), errors="coerce").dropna() if "振幅" in data else pd.Series(dtype=float)

        ma5 = self._mean(close.tail(5))
        ma10 = self._mean(close.tail(10))
        ma20 = self._mean(close.tail(20))
        ma60 = self._mean(close.tail(60))
        volume_ratio5 = None
        if len(volume) >= 6:
            recent_volume = float(volume.iloc[-1])
            previous_avg = self._mean(volume.tail(6).head(5))
            if previous_avg:
                volume_ratio5 = recent_volume / previous_avg

        return ThemeIndicators(
            ret5=self._return(close, 5, latest),
            ret10=self._return(close, 10, latest),
            ret20=self._return(close, 20, latest),
            ret60=self._return(close, 60, latest),
            ma5=ma5,
            ma10=ma10,
            ma20=ma20,
            ma60=ma60,
            volume_ratio5=volume_ratio5,
            avg_amplitude20=self._mean(amplitude.tail(20)) if not amplitude.empty else None,
            above_ma5=latest > ma5 if ma5 else None,
            above_ma20=latest > ma20 if ma20 else None,
            ma_alignment=self._ma_alignment(latest, ma5, ma10, ma20, ma60),
        )

    def _cycle_stage(self, indicators: ThemeIndicators) -> tuple[str, str]:
        ret5 = indicators.ret5 or 0
        ret20 = indicators.ret20 or 0
        ret60 = indicators.ret60 or 0
        volume_ratio = indicators.volume_ratio5 or 1

        if indicators.above_ma20 is False and ret5 <= -5:
            return ("breakdown", "转弱/破位")
        if ret20 >= 12 and ret5 >= 4 and indicators.ma_alignment in {"bullish", "strong_bullish"}:
            return ("acceleration", "加速上涨")
        if ret60 >= 18 and ret20 >= 6 and indicators.ma_alignment in {"bullish", "strong_bullish"}:
            return ("multi_week_trend", "中期趋势")
        if ret20 >= 8 and ret5 < 0 and indicators.above_ma20:
            return ("trend_pullback", "趋势回踩")
        if ret5 >= 7 and ret20 < 8 and volume_ratio >= 1.3:
            return ("event_spike", "短线情绪爆发")
        if ret20 <= -8 and ret5 >= 3:
            return ("bottom_attempt", "超跌反弹尝试")
        if abs(ret20) <= 6:
            return ("range", "震荡观察")
        if ret20 >= 6:
            return ("early_trend", "趋势萌芽")
        return ("weak_rebound", "弱势修复")

    def _horizon(self, indicators: ThemeIndicators, cycle_stage: str) -> tuple[str, str]:
        if cycle_stage == "multi_week_trend":
            return ("multi_week", "多周级别")
        if cycle_stage in {"acceleration", "trend_pullback", "early_trend"}:
            return ("swing", "数日到数周")
        if cycle_stage in {"event_spike", "bottom_attempt"}:
            return ("short_hot", "1-3 日情绪")
        if cycle_stage == "breakdown":
            return ("risk_resolution", "等待修复")
        return ("unclear", "周期不明")

    def _direction_relation(
        self,
        indicators: ThemeIndicators,
        quote: MarketQuote,
        market_status: MarketStatus,
    ) -> tuple[str, str]:
        ret5 = indicators.ret5 or quote.pct_change or 0
        if market_status.mood in {"weak", "very_weak"} and ret5 >= 3 and indicators.above_ma5:
            return ("against_market_breakout", "逆势走强")
        if market_status.mood in {"strong", "neutral"} and ret5 >= 0:
            return ("with_market", "顺市场方向")
        if market_status.mood in {"strong", "neutral"} and ret5 < 0:
            return ("lagging_market", "弱于市场")
        if market_status.mood in {"weak", "very_weak"} and ret5 < 0:
            return ("market_drag", "受市场拖累")
        return ("mixed", "方向不清")

    def _sustainability_score(
        self,
        indicators: ThemeIndicators,
        quote: MarketQuote,
        market_status: MarketStatus,
        cycle_stage: str,
        market_context: dict[str, Any] | None = None,
    ) -> int:
        score = 45
        ret20 = indicators.ret20 or 0
        ret60 = indicators.ret60 or 0
        volume_ratio = indicators.volume_ratio5 or 1
        amplitude = indicators.avg_amplitude20 or 0

        if indicators.ma_alignment == "strong_bullish":
            score += 18
        elif indicators.ma_alignment == "bullish":
            score += 12
        elif indicators.ma_alignment == "bearish":
            score -= 15

        if 6 <= ret20 <= 25:
            score += 12
        elif ret20 > 35:
            score -= 10
        elif ret20 < -8:
            score -= 8

        if ret60 >= 18:
            score += 8
        if 1.1 <= volume_ratio <= 2.2:
            score += 8
        elif volume_ratio > 3:
            score -= 8
        if amplitude > 8:
            score -= 10
        elif 3 <= amplitude <= 6:
            score += 4

        if market_status.mood == "strong":
            score += 8
        elif market_status.mood == "neutral":
            score += 3
        elif market_status.mood == "weak":
            score -= 6
        elif market_status.mood == "very_weak":
            score -= 12

        if cycle_stage == "event_spike":
            score -= 12
        elif cycle_stage == "multi_week_trend":
            score += 8
        elif cycle_stage == "trend_pullback":
            score += 5
        elif cycle_stage == "breakdown":
            score -= 20

        if quote.pct_change is not None and quote.pct_change > 6:
            score -= 6

        context_adjust = self._market_context_adjust(market_context)
        score += context_adjust
        return max(0, min(100, int(round(score))))

    def _sustainability_label(self, score: int) -> str:
        if score >= 75:
            return "持续性较强"
        if score >= 60:
            return "有持续性但需观察分歧"
        if score >= 45:
            return "持续性一般"
        return "偏短线情绪或仍待确认"

    def _theme_temperature(self, indicators: ThemeIndicators, quote: MarketQuote) -> str:
        ret5 = indicators.ret5 or 0
        volume_ratio = indicators.volume_ratio5 or 1
        pct = quote.pct_change or 0
        if ret5 >= 8 or pct >= 5:
            return "高热"
        if ret5 >= 3 and volume_ratio >= 1.1:
            return "升温"
        if ret5 <= -5:
            return "降温"
        return "常温"

    def _operation_bias(self, cycle_stage: str, sustainability_score: int, market_status: MarketStatus) -> str:
        if cycle_stage == "breakdown":
            return "先防守，等待重新站回关键结构后再评估。"
        if cycle_stage == "event_spike":
            return "按短线情绪处理，不把当天热点当成中期方向。"
        if cycle_stage == "trend_pullback" and sustainability_score >= 55:
            return "可以观察回踩承接，避免未确认转强前急于接回。"
        if cycle_stage in {"multi_week_trend", "acceleration"} and sustainability_score >= 60:
            return "顺方向持有或分批处理，回落先区分正常分歧和破位。"
        if market_status.mood in {"weak", "very_weak"}:
            return "市场偏弱，方向再好也要降低仓位和追高冲动。"
        return "保持观察，等待方向和量能进一步确认。"

    def _message_assessment(self, themes: list[str], cycle_stage: str) -> dict[str, str]:
        if cycle_stage == "event_spike":
            impact = "更像情绪或事件催化，需等次日承接确认。"
        elif cycle_stage in {"multi_week_trend", "trend_pullback", "acceleration"}:
            impact = "走势已经体现一定资金持续性，消息若存在更可能是顺方向助推。"
        else:
            impact = "仅凭当前行情难以确认消息持续影响。"
        return {
            "status": "not_connected",
            "credibility": "未接入结构化新闻源，暂不对单条消息真实性打分。",
            "impact": impact,
            "persistence": "后续可接入新闻源、公告、板块资金后进一步判断持续性。",
            "summary": f"当前按 {themes[0] if themes else '未识别主题'} 的价格与量能表现做代理判断。",
        }

    def _stock_context_source(self, stock_context: dict[str, Any] | None) -> dict[str, Any]:
        if not stock_context:
            return {"status": "not_connected", "summary": "未接入个股行业上下文。"}
        industry = stock_context.get("industry") or {}
        return {
            "status": "connected",
            "industry": industry.get("level4") or industry.get("level3") or industry.get("level2"),
            "ths_industry": stock_context.get("ths_industry"),
            "reliability": stock_context.get("reliability"),
            "summary": "行业归属来自巨潮/同花顺匹配，概念标签为中等可信辅助层。",
        }

    def _market_context_signal(
        self,
        market_context: dict[str, Any] | None,
        themes: list[str],
    ) -> dict[str, Any]:
        if not market_context:
            return {"status": "not_connected", "summary": "未接入市场风格上下文。"}
        dominant_style = str(market_context.get("dominant_style") or "unknown")
        dominant_label = str(market_context.get("dominant_style_label") or "方向不明")
        matched = self._theme_matches_style(themes, dominant_style)
        return {
            "status": "connected",
            "dominant_style": dominant_style,
            "dominant_style_label": dominant_label,
            "matched": matched,
            "summary": "个股方向与市场主风格匹配时，持续性加分；逆风格时降低追涨优先级。",
        }

    def _market_context_adjust(self, market_context: dict[str, Any] | None) -> int:
        if not market_context:
            return 0
        dominant_style = str(market_context.get("dominant_style") or "")
        style_scores = market_context.get("style_scores") or {}
        dominant_score = float((style_scores.get(dominant_style) or {}).get("score") or 0)
        if dominant_score >= 65:
            return 4
        if dominant_score <= 40 and dominant_style:
            return -4
        return 0

    def _theme_matches_style(self, themes: list[str], style: str) -> bool:
        text = " ".join(themes)
        if style == "defensive":
            return any(keyword in text for keyword in ["银行", "保险", "电力", "中药", "白酒", "高股息"])
        if style == "growth":
            return any(keyword in text for keyword in ["半导体", "电子", "消费电子", "机器人", "软件", "光电"])
        if style == "cyclical":
            return any(keyword in text for keyword in ["房地产", "有色", "金属", "能源", "煤炭", "化学"])
        return False

    def _evidence(
        self,
        indicators: ThemeIndicators,
        quote: MarketQuote,
        market_status: MarketStatus,
        relation_label: str,
    ) -> list[str]:
        evidence = [f"与市场关系：{relation_label}，当前市场为{market_status.mood_label}。"]
        if indicators.ret20 is not None:
            evidence.append(f"近 20 日涨跌幅 {indicators.ret20:.2f}%。")
        if indicators.ret5 is not None:
            evidence.append(f"近 5 日涨跌幅 {indicators.ret5:.2f}%。")
        if indicators.volume_ratio5 is not None:
            evidence.append(f"最近成交量约为前 5 日均量的 {indicators.volume_ratio5:.2f} 倍。")
        if indicators.ma_alignment != "unknown":
            evidence.append(f"均线结构：{self._ma_alignment_label(indicators.ma_alignment)}。")
        if quote.pct_change is not None:
            evidence.append(f"当日涨跌幅 {quote.pct_change:.2f}%。")
        return evidence

    def _risks(
        self,
        indicators: ThemeIndicators,
        quote: MarketQuote,
        market_status: MarketStatus,
        cycle_stage: str,
    ) -> list[str]:
        risks: list[str] = []
        if market_status.mood in {"weak", "very_weak"}:
            risks.append("市场环境偏弱，题材持续性容易被指数拖累。")
        if cycle_stage == "event_spike":
            risks.append("短线爆发阶段容易次日分化，不能直接当作长期方向。")
        if indicators.avg_amplitude20 and indicators.avg_amplitude20 > 8:
            risks.append("近 20 日平均振幅偏高，追涨和重仓波动压力较大。")
        if quote.pct_change is not None and quote.pct_change > 6:
            risks.append("当日涨幅较大，买点可能偏情绪化。")
        if indicators.ma_alignment == "bearish":
            risks.append("均线结构仍偏弱，反弹持续性需要确认。")
        return risks or ["暂无额外主题风险，但仍需按交易预案执行。"]

    def _theme_bias(self, avg_sustainability: float, avg_edge: float) -> str:
        if avg_sustainability >= 65 and avg_edge >= 15:
            return "可重点跟踪"
        if avg_sustainability >= 55:
            return "观察持续性"
        if avg_edge < 0:
            return "暂不占优"
        return "短线观察"

    def _ma_alignment(
        self,
        latest: float,
        ma5: float | None,
        ma10: float | None,
        ma20: float | None,
        ma60: float | None,
    ) -> str:
        if not all(value is not None and not math.isnan(value) for value in [ma5, ma10, ma20]):
            return "unknown"
        if latest > ma5 > ma10 > ma20 and (ma60 is None or ma20 > ma60):
            return "strong_bullish"
        if latest > ma10 > ma20:
            return "bullish"
        if latest < ma5 < ma10 < ma20:
            return "bearish"
        return "mixed"

    def _ma_alignment_label(self, value: str) -> str:
        labels = {
            "strong_bullish": "强多头排列",
            "bullish": "多头结构",
            "bearish": "空头结构",
            "mixed": "均线缠绕",
            "unknown": "数据不足",
        }
        return labels.get(value, value)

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

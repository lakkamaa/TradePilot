from __future__ import annotations

from typing import Any

import pandas as pd

from tradepilot.models import MarketQuote, MarketStatus, ScoreBreakdown


GROWTH_KEYWORDS = ("半导体", "芯片", "CPO", "光模块", "算力", "PCB", "电子", "消费电子", "光电", "机器人", "软件", "通信")
CYCLICAL_KEYWORDS = ("有色", "金属", "铜", "铝", "化学", "煤炭", "能源", "房地产", "基建")
DEFENSIVE_KEYWORDS = ("银行", "保险", "电力", "高股息", "白酒", "中药")


class MainlineCoreScorer:
    def build(
        self,
        quote: MarketQuote,
        history: pd.DataFrame | None,
        score: ScoreBreakdown,
        market_status: MarketStatus,
        theme_analysis: dict[str, Any] | None,
        stock_context: dict[str, Any] | None,
        market_context: dict[str, Any] | None,
        profile_scores: dict[str, Any] | None,
    ) -> dict[str, Any]:
        indicators = self._history_indicators(quote, history, theme_analysis)
        themes = self._themes(theme_analysis, stock_context)
        style = self._style(themes, stock_context, profile_scores)
        display_themes = self._display_themes(themes, style)
        board_matches = self._board_matches(themes, stock_context, market_context)

        style_fit = self._style_fit(style, market_context, market_status)
        board_strength = self._board_strength(board_matches, style_fit, market_context)
        relative_strength = self._relative_strength(score, indicators, quote)
        continuity = self._continuity(theme_analysis, indicators, market_status)
        volume_confirm = self._volume_confirm(indicators, quote)
        recognition = self._recognition(themes, stock_context, board_matches, style, market_context)
        position_quality = self._position_quality(indicators, theme_analysis)
        crowding_control = self._crowding_control(indicators, quote, profile_scores)

        dimensions = [
            self._metric("style_fit", "风格贴合", style_fit, "是否贴合当前成长/周期/防守主风格"),
            self._metric("board_strength", "板块强度", board_strength, "所属行业或概念是否在强势板块附近"),
            self._metric("relative_strength", "个股强度", relative_strength, "是否跑赢市场并形成趋势优势"),
            self._metric("continuity", "持续性", continuity, "是否像连续主线，而不是一日游"),
            self._metric("volume_confirm", "资金确认", volume_confirm, "上涨或修复是否有成交量确认"),
            self._metric("recognition", "辨识度", recognition, "主题、行业和概念是否清晰，是否只是沾边"),
            self._metric("position_quality", "位置质量", position_quality, "当前位置是否适合参与，而不是高位拥挤"),
            self._metric("crowding_control", "拥挤控制", crowding_control, "分歧、过热和冲高回落压力是否可控"),
        ]
        weighted_score = self._weighted_score({item["key"]: item["score"] for item in dimensions})
        level = self._level(weighted_score, board_strength, recognition, style_fit)

        return {
            "version": "mainline-v0.1-2026-06-03",
            "score": weighted_score,
            "level": level["level"],
            "label": level["label"],
            "summary": self._summary(level["level"], style, display_themes, board_matches),
            "style": style,
            "style_label": self._style_label(style),
            "themes": display_themes,
            "dimensions": dimensions,
            "dimension_scores": {item["key"]: item["score"] for item in dimensions},
            "board_matches": board_matches,
            "evidence": self._evidence(display_themes, indicators, market_context, board_matches),
            "decision_notes": self._decision_notes(level["level"], quote, profile_scores, board_matches, indicators),
            "risk_notes": self._risk_notes(level["level"], indicators, quote, profile_scores, board_matches),
            "data_limits": [
                "主线核心度主要基于行业/概念归属、市场风格、板块强弱、个股趋势和量能。",
                "暂未接入全市场人气排名、成交额排名、龙虎榜和实时成分股，核心/边缘判断仍需结合盘面复核。",
            ],
        }

    def _history_indicators(
        self,
        quote: MarketQuote,
        history: pd.DataFrame | None,
        theme_analysis: dict[str, Any] | None,
    ) -> dict[str, Any]:
        theme_indicators = (theme_analysis or {}).get("indicators") or {}
        indicators = {
            "ret5": self._as_float(theme_indicators.get("ret5")),
            "ret10": self._as_float(theme_indicators.get("ret10")),
            "ret20": self._as_float(theme_indicators.get("ret20")),
            "ret60": self._as_float(theme_indicators.get("ret60")),
            "volume_ratio5": self._as_float(theme_indicators.get("volume_ratio5")),
            "avg_amplitude20": self._as_float(theme_indicators.get("avg_amplitude20")),
            "ma_alignment": str(theme_indicators.get("ma_alignment") or "unknown"),
        }
        if history is None or history.empty or "收盘" not in history.columns:
            return indicators

        close = pd.to_numeric(history["收盘"], errors="coerce").dropna()
        volume = pd.to_numeric(history.get("成交量"), errors="coerce").dropna() if "成交量" in history else pd.Series(dtype=float)
        latest = quote.current_price or (float(close.iloc[-1]) if len(close) else None)
        if latest is not None:
            indicators["ret5"] = indicators["ret5"] if indicators["ret5"] is not None else self._return(close, 5, latest)
            indicators["ret20"] = indicators["ret20"] if indicators["ret20"] is not None else self._return(close, 20, latest)
        if len(volume) >= 6 and indicators["volume_ratio5"] is None:
            previous_avg = self._mean(volume.tail(6).head(5))
            indicators["volume_ratio5"] = float(volume.iloc[-1]) / previous_avg if previous_avg else None
        return indicators

    def _style_fit(
        self,
        style: str,
        market_context: dict[str, Any] | None,
        market_status: MarketStatus,
    ) -> int:
        if not market_context:
            base = 48
            if market_status.mood == "strong":
                base += 8
            elif market_status.mood in {"weak", "very_weak"}:
                base -= 6
            return base
        dominant = str(market_context.get("dominant_style") or "")
        style_scores = market_context.get("style_scores") or {}
        own_style_score = float((style_scores.get(style) or {}).get("score") or 0)
        dominant_score = float((style_scores.get(dominant) or {}).get("score") or 0)
        value = 48
        if style and dominant and style == dominant:
            value += 24
        elif style != "neutral" and dominant:
            value -= 8
        if own_style_score:
            value += (own_style_score - 50) * 0.45
        if dominant_score >= 68 and style != dominant:
            value -= 7
        return round(max(0, min(100, value)))

    def _board_strength(
        self,
        board_matches: list[dict[str, Any]],
        style_fit: int,
        market_context: dict[str, Any] | None,
    ) -> int:
        if board_matches:
            best = max(board_matches, key=lambda item: item.get("score") or 0)
            value = float(best.get("score") or 45)
            if best.get("rank_bucket") == "leading":
                value += 10
            elif best.get("rank_bucket") == "lagging":
                value -= 14
            return round(max(0, min(100, value)))
        if not market_context:
            return 45
        return round(max(0, min(100, 38 + style_fit * 0.35)))

    def _relative_strength(
        self,
        score: ScoreBreakdown,
        indicators: dict[str, Any],
        quote: MarketQuote,
    ) -> int:
        value = 42 + score.opportunity_score * 0.32 - score.risk_score * 0.08
        ret5 = indicators.get("ret5") or 0
        ret20 = indicators.get("ret20") or 0
        pct = quote.pct_change or 0
        if ret5 >= 5:
            value += 10
        elif ret5 < -3:
            value -= 10
        if 8 <= ret20 <= 35:
            value += 12
        elif ret20 > 45:
            value -= 8
        elif ret20 < -8:
            value -= 12
        if pct >= 2:
            value += 5
        elif pct <= -2:
            value -= 6
        if indicators.get("ma_alignment") == "strong_bullish":
            value += 10
        elif indicators.get("ma_alignment") == "bearish":
            value -= 15
        return round(max(0, min(100, value)))

    def _continuity(
        self,
        theme_analysis: dict[str, Any] | None,
        indicators: dict[str, Any],
        market_status: MarketStatus,
    ) -> int:
        value = 42 + int((theme_analysis or {}).get("sustainability_score") or 0) * 0.45
        stage = str((theme_analysis or {}).get("cycle_stage") or "")
        if stage in {"multi_week_trend", "acceleration", "early_trend"}:
            value += 10
        elif stage == "event_spike":
            value -= 12
        elif stage == "breakdown":
            value -= 20
        ret20 = indicators.get("ret20") or 0
        ret60 = indicators.get("ret60") or 0
        if ret20 >= 8 and ret60 >= 12:
            value += 7
        if market_status.mood in {"weak", "very_weak"}:
            value -= 6
        return round(max(0, min(100, value)))

    def _volume_confirm(self, indicators: dict[str, Any], quote: MarketQuote) -> int:
        volume_ratio = indicators.get("volume_ratio5")
        pct = quote.pct_change or 0
        if volume_ratio is None:
            return 45
        value = 45
        if 1.1 <= volume_ratio <= 2.3 and pct >= 0:
            value += 24
        elif 0.8 <= volume_ratio < 1.1 and pct >= 0:
            value += 8
        elif volume_ratio > 2.8 and pct < 0:
            value -= 20
        elif volume_ratio > 2.8 and pct >= 0:
            value += 6
        elif volume_ratio < 0.65:
            value -= 10
        return round(max(0, min(100, value)))

    def _recognition(
        self,
        themes: list[str],
        stock_context: dict[str, Any] | None,
        board_matches: list[dict[str, Any]],
        style: str,
        market_context: dict[str, Any] | None,
    ) -> int:
        text = " ".join(themes)
        value = 35
        if themes and "未识别" not in themes:
            value += 15
        if (stock_context or {}).get("ths_industry"):
            value += 12
        reliability = (stock_context or {}).get("reliability") or {}
        if reliability.get("industry") == "high":
            value += 7
        if reliability.get("concepts") in {"medium", "high"}:
            value += 7
        if board_matches:
            value += 14
        dominant = str((market_context or {}).get("dominant_style") or "")
        if style and dominant and style == dominant:
            value += 8
        if self._has_core_keyword(text, style):
            value += 10
        if "未识别" in text:
            value -= 12
        return round(max(0, min(100, value)))

    def _position_quality(self, indicators: dict[str, Any], theme_analysis: dict[str, Any] | None) -> int:
        ret20 = indicators.get("ret20") or 0
        ret5 = indicators.get("ret5") or 0
        amplitude = indicators.get("avg_amplitude20") or 0
        stage = str((theme_analysis or {}).get("cycle_stage") or "")
        value = 55
        if 5 <= ret20 <= 25:
            value += 18
        elif 25 < ret20 <= 40:
            value += 5
        elif ret20 > 40:
            value -= 14
        elif ret20 < -8:
            value -= 12
        if ret5 > 12:
            value -= 8
        elif -2 <= ret5 <= 8:
            value += 6
        if stage == "trend_pullback":
            value += 10
        elif stage == "event_spike":
            value -= 10
        if amplitude >= 9:
            value -= 10
        return round(max(0, min(100, value)))

    def _crowding_control(
        self,
        indicators: dict[str, Any],
        quote: MarketQuote,
        profile_scores: dict[str, Any] | None,
    ) -> int:
        value = 68
        ret20 = indicators.get("ret20") or 0
        ret5 = indicators.get("ret5") or 0
        amplitude = indicators.get("avg_amplitude20") or 0
        pct = quote.pct_change or 0
        volatility = ((profile_scores or {}).get("dimensions") or {}).get("volatility")
        if ret20 > 35:
            value -= 16
        if ret5 > 12:
            value -= 10
        if pct > 6:
            value -= 10
        if amplitude > 8:
            value -= 10
        if volatility and float(volatility) >= 75:
            value -= 10
        return round(max(0, min(100, value)))

    def _board_matches(
        self,
        themes: list[str],
        stock_context: dict[str, Any] | None,
        market_context: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        if not market_context:
            return []
        names = [str((stock_context or {}).get("ths_industry") or "")]
        industry = (stock_context or {}).get("industry") or {}
        names.extend(str(industry.get(key) or "") for key in ["level4", "level3", "level2"])
        names.extend(themes)
        names = [item for item in names if item and item != "未识别"]
        output: list[dict[str, Any]] = []
        for bucket, boards in [("leading", market_context.get("leading_boards") or []), ("lagging", market_context.get("lagging_boards") or [])]:
            for board in boards:
                board_name = str(board.get("name") or "")
                if not board_name:
                    continue
                matched_by = self._matched_by(board_name, names)
                if matched_by:
                    output.append(
                        {
                            "name": board_name,
                            "matched_by": matched_by,
                            "rank_bucket": bucket,
                            "style": board.get("style"),
                            "style_label": board.get("style_label"),
                            "score": board.get("score"),
                            "ret1": board.get("ret1"),
                            "ret5": board.get("ret5"),
                            "ret20": board.get("ret20"),
                            "volume_ratio5": board.get("volume_ratio5"),
                        }
                    )
        deduped: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for item in output:
            key = (str(item["name"]), str(item["rank_bucket"]))
            if key not in seen:
                deduped.append(item)
                seen.add(key)
        return deduped

    def _level(self, score: int, board_strength: int, recognition: int, style_fit: int) -> dict[str, str]:
        if score >= 78 and board_strength >= 68 and recognition >= 65:
            return {"level": "mainline_core", "label": "主线核心"}
        if score >= 66 and style_fit >= 55 and recognition >= 55:
            return {"level": "mainline_edge", "label": "主线边缘"}
        if score >= 54:
            return {"level": "rotation_candidate", "label": "轮动候选"}
        if score >= 42:
            return {"level": "theme_shadow", "label": "主题沾边"}
        return {"level": "non_mainline", "label": "非主线"}

    def _weighted_score(self, scores: dict[str, int]) -> int:
        weights = {
            "style_fit": 0.15,
            "board_strength": 0.18,
            "relative_strength": 0.16,
            "continuity": 0.15,
            "volume_confirm": 0.1,
            "recognition": 0.12,
            "position_quality": 0.07,
            "crowding_control": 0.07,
        }
        value = sum(scores.get(key, 0) * weight for key, weight in weights.items())
        return round(max(0, min(100, value)))

    def _summary(
        self,
        level: str,
        style: str,
        themes: list[str],
        board_matches: list[dict[str, Any]],
    ) -> str:
        theme = " / ".join(themes[:3]) if themes else "未识别"
        board = board_matches[0]["name"] if board_matches else "未匹配强板块"
        if level == "mainline_core":
            return f"{theme} 与当前市场主线和强板块匹配度较高，属于优先比较对象。"
        if level == "mainline_edge":
            return f"{theme} 方向顺风但核心辨识度或板块强度仍需确认，按主线边缘处理。"
        if level == "rotation_candidate":
            return f"{theme} 有轮动机会，但暂不能按核心主线给高仓位溢价。"
        if level == "theme_shadow":
            return f"{theme} 更像主题沾边，当前匹配板块为 {board}，追涨优先级要降低。"
        return f"{theme} 暂未体现主线核心特征，除非买点极好，否则不宜用主线仓位处理。"

    def _decision_notes(
        self,
        level: str,
        quote: MarketQuote,
        profile_scores: dict[str, Any] | None,
        board_matches: list[dict[str, Any]],
        indicators: dict[str, Any],
    ) -> list[str]:
        notes: list[str] = []
        intraday = (profile_scores or {}).get("intraday") or {}
        if level == "mainline_core":
            notes.append("可优先和持仓池比较，但仍要等日内承接或突破确认，不直接追情绪高点。")
        elif level == "mainline_edge":
            notes.append("按主线边缘票处理：适合观察和轻仓试错，不适合替代核心票满仓。")
        elif level in {"theme_shadow", "non_mainline"}:
            notes.append("不是主线核心，买入前需要更低买点、更强承接或明确套利理由。")
        else:
            notes.append("属于轮动候选，重点比较它和当前持仓的机会成本。")
        if intraday.get("state_code") in {"fade", "weak_down"}:
            notes.append(f"日内为{intraday.get('state')}，重新站回 {intraday.get('watch_price') or '-'} 前不提高仓位。")
        if quote.pct_change is not None and quote.pct_change > 5:
            notes.append("当日涨幅偏高，若不是核心主线且无放量承接，避免把追涨当确认。")
        if board_matches:
            best = board_matches[0]
            notes.append(f"匹配板块：{best.get('name')}，近 5 日 {best.get('ret5') if best.get('ret5') is not None else '-'}%。")
        elif indicators.get("ret5") is not None:
            notes.append(f"个股近 5 日 {indicators.get('ret5'):.2f}%，但暂未匹配到领先行业。")
        return notes

    def _risk_notes(
        self,
        level: str,
        indicators: dict[str, Any],
        quote: MarketQuote,
        profile_scores: dict[str, Any] | None,
        board_matches: list[dict[str, Any]],
    ) -> list[str]:
        risks: list[str] = []
        if level in {"theme_shadow", "non_mainline"}:
            risks.append("非核心票在结构性行情里容易被核心方向抽血。")
        if indicators.get("ret20") and indicators["ret20"] > 35:
            risks.append("近 20 日涨幅较大，若买点偏高容易承受较大回撤。")
        if quote.pct_change is not None and quote.pct_change > 6:
            risks.append("当日涨幅过高，短线分歧后容易出现冲高回落。")
        if ((profile_scores or {}).get("dimensions") or {}).get("volatility", 0) >= 75:
            risks.append("情绪波动分高，主线判断再好也要降低无预案满仓。")
        if board_matches and board_matches[0].get("rank_bucket") == "lagging":
            risks.append("所属板块在落后列表中，个股强势可能只是独立波动。")
        return risks or ["暂无额外主线风险，但仍需结合止损和仓位预案。"]

    def _evidence(
        self,
        themes: list[str],
        indicators: dict[str, Any],
        market_context: dict[str, Any] | None,
        board_matches: list[dict[str, Any]],
    ) -> list[str]:
        evidence = [f"主题/概念：{' / '.join(themes[:4]) if themes else '未识别'}。"]
        if market_context:
            evidence.append(f"市场主风格：{market_context.get('dominant_style_label') or '方向不明'}。")
        if board_matches:
            best = board_matches[0]
            evidence.append(
                f"匹配{best.get('rank_bucket') == 'leading' and '领先' or '落后'}行业 {best.get('name')}，板块分 {best.get('score') or '-'}。"
            )
        else:
            evidence.append("未匹配到当前领先行业，可能是边缘方向或数据不足。")
        for key, label in [("ret5", "近 5 日"), ("ret20", "近 20 日")]:
            if indicators.get(key) is not None:
                evidence.append(f"{label}涨跌幅 {indicators[key]:.2f}%。")
        if indicators.get("volume_ratio5") is not None:
            evidence.append(f"成交量约为前 5 日均量 {indicators['volume_ratio5']:.2f} 倍。")
        return evidence

    def _themes(self, theme_analysis: dict[str, Any] | None, stock_context: dict[str, Any] | None) -> list[str]:
        themes = list((theme_analysis or {}).get("themes") or [])
        for item in (stock_context or {}).get("concepts") or []:
            if item not in themes:
                themes.append(item)
        ths_industry = (stock_context or {}).get("ths_industry")
        if ths_industry and ths_industry not in themes:
            themes.append(str(ths_industry))
        return themes or ["未识别"]

    def _display_themes(self, themes: list[str], style: str) -> list[str]:
        if style == "growth":
            filtered = [item for item in themes if any(keyword in item for keyword in GROWTH_KEYWORDS)]
        elif style == "cyclical":
            filtered = [item for item in themes if any(keyword in item for keyword in CYCLICAL_KEYWORDS)]
        elif style == "defensive":
            filtered = [item for item in themes if any(keyword in item for keyword in DEFENSIVE_KEYWORDS)]
        else:
            filtered = []
        output: list[str] = []
        for item in filtered or themes:
            if item and item != "未识别" and item not in output:
                output.append(item)
        return output or ["未识别"]

    def _style(
        self,
        themes: list[str],
        stock_context: dict[str, Any] | None,
        profile_scores: dict[str, Any] | None,
    ) -> str:
        text = " ".join(
            themes
            + [
                str((stock_context or {}).get("ths_industry") or ""),
                str(((stock_context or {}).get("industry") or {}).get("level4") or ""),
            ]
        )
        if any(keyword in text for keyword in GROWTH_KEYWORDS):
            return "growth"
        if any(keyword in text for keyword in CYCLICAL_KEYWORDS):
            return "cyclical"
        if any(keyword in text for keyword in DEFENSIVE_KEYWORDS):
            return "defensive"
        profile_style = str((profile_scores or {}).get("style") or "")
        if profile_style and profile_style != "neutral":
            return profile_style
        return "neutral"

    def _style_label(self, style: str) -> str:
        return {
            "growth": "成长/科技",
            "cyclical": "周期/政策",
            "defensive": "防守/低波动",
            "neutral": "中性/未识别",
        }.get(style, style)

    def _has_core_keyword(self, text: str, style: str) -> bool:
        if style == "growth":
            return any(keyword in text for keyword in GROWTH_KEYWORDS)
        if style == "cyclical":
            return any(keyword in text for keyword in CYCLICAL_KEYWORDS)
        if style == "defensive":
            return any(keyword in text for keyword in DEFENSIVE_KEYWORDS)
        return False

    def _matched_by(self, board_name: str, names: list[str]) -> str | None:
        compact_board = self._compact(board_name)
        for name in names:
            compact_name = self._compact(name)
            if not compact_name:
                continue
            if compact_name in compact_board or compact_board in compact_name:
                return name
        return None

    def _metric(self, key: str, label: str, score: int, hint: str) -> dict[str, Any]:
        return {"key": key, "label": label, "score": score, "hint": hint}

    def _compact(self, value: str) -> str:
        return value.replace("行业", "").replace("概念", "").replace("制造", "").replace("服务", "").strip()

    def _as_float(self, value: Any) -> float | None:
        try:
            if value is None:
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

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

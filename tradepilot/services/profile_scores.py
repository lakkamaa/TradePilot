from __future__ import annotations

from typing import Any

import pandas as pd

from tradepilot.models import MarketQuote, MarketStatus, Position, ScoreBreakdown


DEFENSIVE_KEYWORDS = ("银行", "保险", "电力", "高股息", "白酒", "中药", "煤炭")
GROWTH_KEYWORDS = ("半导体", "电子", "消费电子", "机器人", "光电", "软件", "通信")
CYCLICAL_KEYWORDS = ("房地产", "有色", "金属", "能源", "化学", "煤炭")


class ProfileScoreBuilder:
    def build(
        self,
        quote: MarketQuote,
        history: pd.DataFrame | None,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        theme_analysis: dict[str, Any] | None,
        expectation: dict[str, Any] | None,
        stock_context: dict[str, Any] | None,
        market_context: dict[str, Any] | None,
    ) -> dict[str, Any]:
        indicators = self._history_indicators(quote, history)
        intraday = self._intraday_analysis(quote, indicators, score)
        style = self._style(stock_context, theme_analysis)
        market_fit = self._market_fit(style, market_status, market_context)

        stability = self._stability_score(score, indicators, style, market_status)
        trend = self._trend_score(score, indicators, theme_analysis)
        reversal = self._reversal_score(score, indicators, intraday, theme_analysis, market_status)
        intraday_score = intraday["score"]
        volume = self._volume_score(quote, indicators, intraday)
        winrate = self._winrate_score(expectation, score)
        upside = self._upside_score(expectation)
        payoff = self._payoff_score(expectation)
        volatility_risk = self._volatility_risk_score(score, indicators, quote, style)

        radar = [
            self._metric("stability", "防守稳定", stability, "越高越稳，适合弱市和低波动持有"),
            self._metric("trend", "趋势质量", trend, "越高越像顺趋势持有或回踩买点"),
            self._metric("reversal", "反转弹性", reversal, "越高越像高弹性修复票，但不代表低风险"),
            self._metric("intraday", "日内承接", intraday_score, "越高越说明日内有承接或弱转强迹象"),
            self._metric("volume", "量能确认", volume, "越高越说明上涨/修复有量能配合"),
            self._metric("winrate", "胜率质量", winrate, "越高越说明计划触发后的胜率假设更好"),
            self._metric("upside", "收益空间", upside, "越高越说明目标空间更大，但仍需结合风险"),
            self._metric("payoff", "赔率质量", payoff, "越高越说明目标空间相对止损更划算"),
            self._metric("volatility", "情绪波动", volatility_risk, "越高越容易受情绪和风格切换扰动"),
            self._metric("market_fit", "市场顺风", market_fit, "越高越贴合当前市场主风格"),
        ]
        profile_type = self._profile_type(
            stability=stability,
            trend=trend,
            reversal=reversal,
            intraday=intraday_score,
            volatility_risk=volatility_risk,
            market_fit=market_fit,
        )

        return {
            "version": "profile-v0.1-2026-06-02",
            "profile_type": profile_type["type"],
            "profile_label": profile_type["label"],
            "profile_summary": profile_type["summary"],
            "style": style,
            "radar": radar,
            "dimensions": {item["key"]: item["score"] for item in radar},
            "intraday": intraday,
            "execution_focus": self._execution_focus(profile_type["type"], intraday, volatility_risk, market_fit),
            "comparison_notes": self._comparison_notes(style, stability, reversal, volatility_risk),
            "data_limits": [
                "当前日内判断主要使用现价、开盘、最高、最低、涨跌幅和成交量做代理。",
                "未接入逐笔/分钟线前，承接、探底和放量判断只能作为辅助信号。",
            ],
        }

    def _history_indicators(self, quote: MarketQuote, history: pd.DataFrame | None) -> dict[str, Any]:
        if history is None or history.empty or "收盘" not in history.columns:
            return {"latest": quote.current_price}
        close = pd.to_numeric(history["收盘"], errors="coerce").dropna()
        high = pd.to_numeric(history.get("最高"), errors="coerce").dropna() if "最高" in history else close
        low = pd.to_numeric(history.get("最低"), errors="coerce").dropna() if "最低" in history else close
        volume = pd.to_numeric(history.get("成交量"), errors="coerce").dropna() if "成交量" in history else pd.Series(dtype=float)
        amplitude = pd.to_numeric(history.get("振幅"), errors="coerce").dropna() if "振幅" in history else pd.Series(dtype=float)
        latest = quote.current_price or (float(close.iloc[-1]) if len(close) else None)
        ma5 = self._mean(close.tail(5))
        ma10 = self._mean(close.tail(10))
        ma20 = self._mean(close.tail(20))
        ma60 = self._mean(close.tail(60))
        volume_avg20 = self._mean(volume.tail(20)) if len(volume) else None
        volume_ratio20 = None
        if quote.volume and volume_avg20:
            volume_ratio20 = quote.volume / volume_avg20
        return {
            "latest": latest,
            "ma5": ma5,
            "ma10": ma10,
            "ma20": ma20,
            "ma60": ma60,
            "ret5": self._return(close, 5, latest),
            "ret20": self._return(close, 20, latest),
            "ret60": self._return(close, 60, latest),
            "high20": self._max(high.tail(20)),
            "low20": self._min(low.tail(20)),
            "avg_amplitude20": self._mean(amplitude.tail(20)) if len(amplitude) else None,
            "volume_ratio20": volume_ratio20,
            "above_ma5": bool(latest and ma5 and latest > ma5),
            "above_ma20": bool(latest and ma20 and latest > ma20),
        }

    def _intraday_analysis(
        self,
        quote: MarketQuote,
        indicators: dict[str, Any],
        score: ScoreBreakdown,
    ) -> dict[str, Any]:
        current = quote.current_price
        open_price = quote.open_price
        high = quote.high_price
        low = quote.low_price
        previous_close = quote.previous_close

        if not current or not high or not low or high <= low:
            return {
                "score": 35,
                "state": "日内数据不足",
                "state_code": "missing",
                "day_position_pct": None,
                "low_rebound_pct": None,
                "high_pullback_pct": None,
                "open_change_pct": None,
                "support_signal": "缺少分时高低点，暂不判断承接。",
                "reversal_signal": "等待行情数据恢复。",
                "breakout_signal": "等待行情数据恢复。",
                "key_price": score.stop_loss_price,
                "watch_price": current,
                "risk_price": score.stop_loss_price,
                "evidence": ["日内高低点或现价缺失。"],
            }

        day_position = (current - low) / (high - low)
        low_rebound_pct = (current - low) / low * 100 if low else None
        high_pullback_pct = (current - high) / high * 100 if high else None
        open_change_pct = (current - open_price) / open_price * 100 if open_price else None
        prev_change_pct = (current - previous_close) / previous_close * 100 if previous_close else quote.pct_change
        volume_ratio = indicators.get("volume_ratio20")

        score_value = 42
        score_value += max(-18, min(18, (day_position - 0.5) * 36))
        if open_change_pct is not None:
            score_value += max(-12, min(12, open_change_pct * 2.5))
        if low_rebound_pct is not None and low_rebound_pct >= 1.5:
            score_value += 8
        if high_pullback_pct is not None and high_pullback_pct <= -2.5 and day_position < 0.55:
            score_value -= 12
        if volume_ratio and 1.1 <= volume_ratio <= 2.5 and (prev_change_pct or 0) >= 0:
            score_value += 7
        elif volume_ratio and volume_ratio > 2.6 and (prev_change_pct or 0) < 0:
            score_value -= 8

        state_code = "range"
        if day_position >= 0.78 and (open_change_pct or 0) > 0.5:
            state_code = "strong_push"
            state = "强势上攻"
        elif day_position >= 0.62 and (low_rebound_pct or 0) >= 1.5 and (open_change_pct or 0) >= -0.3:
            state_code = "bottom_rebound"
            state = "探底回升"
        elif day_position <= 0.35 and (high_pullback_pct or 0) <= -2:
            state_code = "fade"
            state = "冲高回落"
        elif day_position <= 0.28 and (open_change_pct or 0) < -0.5:
            state_code = "weak_down"
            state = "弱势下探"
        elif day_position >= 0.55:
            state_code = "supporting"
            state = "承接观察"
        else:
            state = "日内震荡"

        ma5 = indicators.get("ma5")
        ma20 = indicators.get("ma20")
        watch_price = self._first_number([open_price, previous_close, ma5, current])
        risk_price = self._first_number([score.stop_loss_price, low, ma20])
        breakout_price = high

        return {
            "score": round(max(0, min(100, score_value))),
            "state": state,
            "state_code": state_code,
            "day_position_pct": round(day_position, 2),
            "low_rebound_pct": self._round(low_rebound_pct),
            "high_pullback_pct": self._round(high_pullback_pct),
            "open_change_pct": self._round(open_change_pct),
            "volume_ratio20": self._round(volume_ratio),
            "support_signal": self._support_signal(state_code, low, risk_price),
            "reversal_signal": self._reversal_signal(state_code, watch_price, ma5),
            "breakout_signal": self._breakout_signal(state_code, breakout_price, volume_ratio),
            "key_price": round(watch_price, 2) if watch_price else None,
            "watch_price": round(watch_price, 2) if watch_price else None,
            "risk_price": round(risk_price, 2) if risk_price else None,
            "breakout_price": round(breakout_price, 2) if breakout_price else None,
            "evidence": self._intraday_evidence(day_position, low_rebound_pct, high_pullback_pct, open_change_pct, volume_ratio),
        }

    def _stability_score(
        self,
        score: ScoreBreakdown,
        indicators: dict[str, Any],
        style: str,
        market_status: MarketStatus,
    ) -> int:
        value = 62 - score.risk_score * 0.35 + score.opportunity_score * 0.12
        amplitude = indicators.get("avg_amplitude20")
        if amplitude is not None:
            value += max(-18, min(12, (5.5 - amplitude) * 3.2))
        if style == "defensive":
            value += 18
        elif style == "growth":
            value -= 7
        if market_status.mood in {"weak", "very_weak"} and style == "defensive":
            value += 8
        return round(max(0, min(100, value)))

    def _trend_score(
        self,
        score: ScoreBreakdown,
        indicators: dict[str, Any],
        theme_analysis: dict[str, Any] | None,
    ) -> int:
        value = 38 + score.opportunity_score * 0.35 - score.risk_score * 0.1
        ret5 = indicators.get("ret5") or 0
        ret20 = indicators.get("ret20") or 0
        if indicators.get("above_ma5"):
            value += 8
        if indicators.get("above_ma20"):
            value += 10
        if 2 <= ret5 <= 12:
            value += 7
        elif ret5 > 18:
            value -= 8
        if 5 <= ret20 <= 28:
            value += 8
        stage = str((theme_analysis or {}).get("cycle_stage") or "")
        if stage in {"multi_week_trend", "early_trend", "trend_pullback"}:
            value += 9
        elif stage in {"breakdown", "weak_rebound"}:
            value -= 10
        return round(max(0, min(100, value)))

    def _reversal_score(
        self,
        score: ScoreBreakdown,
        indicators: dict[str, Any],
        intraday: dict[str, Any],
        theme_analysis: dict[str, Any] | None,
        market_status: MarketStatus,
    ) -> int:
        value = 34
        ret5 = indicators.get("ret5") or 0
        ret20 = indicators.get("ret20") or 0
        high20 = indicators.get("high20")
        low20 = indicators.get("low20")
        latest = indicators.get("latest")
        if latest and high20 and low20 and high20 > low20:
            position20 = (latest - low20) / (high20 - low20)
            if position20 <= 0.35:
                value += 14
            elif position20 >= 0.82:
                value -= 8
        if ret20 <= -8 and ret5 >= -2:
            value += 15
        if ret5 <= -5:
            value += 8
        if intraday.get("state_code") in {"bottom_rebound", "supporting"}:
            value += 16
        if score.risk_score >= 62:
            value += 8
        if score.risk_score >= 78:
            value -= 8
        stage = str((theme_analysis or {}).get("cycle_stage") or "")
        if stage in {"bottom_attempt", "trend_pullback"}:
            value += 12
        elif stage == "breakdown":
            value -= 10
        if market_status.mood in {"strong", "neutral"}:
            value += 5
        return round(max(0, min(100, value)))

    def _volume_score(
        self,
        quote: MarketQuote,
        indicators: dict[str, Any],
        intraday: dict[str, Any],
    ) -> int:
        volume_ratio = indicators.get("volume_ratio20") or intraday.get("volume_ratio20")
        pct = quote.pct_change or 0
        value = 45
        if volume_ratio is None:
            return value
        if 1.1 <= volume_ratio <= 2.2 and pct >= 0:
            value += 24
        elif 0.75 <= volume_ratio < 1.1 and pct >= 0:
            value += 8
        elif volume_ratio > 2.8 and pct < 0:
            value -= 18
        elif volume_ratio > 2.8 and pct >= 0:
            value += 6
        elif volume_ratio < 0.65:
            value -= 8
        if intraday.get("state_code") in {"bottom_rebound", "strong_push"}:
            value += 8
        return round(max(0, min(100, value)))

    def _payoff_score(self, expectation: dict[str, Any] | None) -> int:
        if not expectation:
            return 40
        expected_return = float(expectation.get("expected_return_pct") or 0)
        risk_reward = float(expectation.get("risk_reward_ratio") or 0)
        win_probability = float(expectation.get("win_probability") or 0)
        value = 42 + expected_return * 6 + risk_reward * 12 + (win_probability - 0.45) * 45
        grade = str(expectation.get("payoff_grade") or "")
        value += {"A": 15, "B": 8, "C": 0, "D": -10}.get(grade, 0)
        return round(max(0, min(100, value)))

    def _winrate_score(self, expectation: dict[str, Any] | None, score: ScoreBreakdown) -> int:
        if not expectation:
            value = 42 + score.opportunity_score * 0.25 - score.risk_score * 0.18
            return round(max(0, min(100, value)))
        win_probability = float(expectation.get("win_probability") or 0)
        value = win_probability * 100
        grade = str(expectation.get("payoff_grade") or "")
        value += {"A": 8, "B": 4, "C": 0, "D": -6}.get(grade, 0)
        if score.risk_score >= 70:
            value -= 8
        return round(max(0, min(100, value)))

    def _upside_score(self, expectation: dict[str, Any] | None) -> int:
        if not expectation:
            return 40
        upside = float(expectation.get("upside_pct") or 0)
        stretch_upside = float(expectation.get("stretch_upside_pct") or 0)
        expected_return = float(expectation.get("expected_return_pct") or 0)
        value = 36 + upside * 3.2 + stretch_upside * 1.2 + max(-12, min(16, expected_return * 4))
        return round(max(0, min(100, value)))

    def _volatility_risk_score(
        self,
        score: ScoreBreakdown,
        indicators: dict[str, Any],
        quote: MarketQuote,
        style: str,
    ) -> int:
        value = 28 + score.risk_score * 0.55
        amplitude = indicators.get("avg_amplitude20")
        if amplitude is not None:
            value += max(-10, min(28, (amplitude - 3) * 4))
        if abs(quote.pct_change or 0) >= 4:
            value += 10
        if style == "growth":
            value += 8
        elif style == "defensive":
            value -= 10
        return round(max(0, min(100, value)))

    def _market_fit(
        self,
        style: str,
        market_status: MarketStatus,
        market_context: dict[str, Any] | None,
    ) -> int:
        value = 48
        if market_status.mood == "strong":
            value += 10
        elif market_status.mood == "neutral":
            value += 4
        elif market_status.mood == "weak":
            value -= 7
        elif market_status.mood == "very_weak":
            value -= 14
        dominant = str((market_context or {}).get("dominant_style") or "")
        style_scores = (market_context or {}).get("style_scores") or {}
        style_score = float((style_scores.get(style) or {}).get("score") or 0)
        if dominant and dominant == style:
            value += 20
        elif dominant:
            value -= 6
        if style_score:
            value += (style_score - 50) * 0.35
        return round(max(0, min(100, value)))

    def _style(self, stock_context: dict[str, Any] | None, theme_analysis: dict[str, Any] | None) -> str:
        words = " ".join(
            [
                str((stock_context or {}).get("ths_industry") or ""),
                " ".join(str(item) for item in (stock_context or {}).get("concepts", [])),
                " ".join(str(item) for item in (theme_analysis or {}).get("themes", [])),
            ]
        )
        if any(keyword in words for keyword in DEFENSIVE_KEYWORDS):
            return "defensive"
        if any(keyword in words for keyword in CYCLICAL_KEYWORDS):
            return "cyclical"
        if any(keyword in words for keyword in GROWTH_KEYWORDS):
            return "growth"
        return "neutral"

    def _profile_type(
        self,
        stability: int,
        trend: int,
        reversal: int,
        intraday: int,
        volatility_risk: int,
        market_fit: int,
    ) -> dict[str, str]:
        if stability >= 68 and volatility_risk <= 55:
            return {
                "type": "defensive_stable",
                "label": "防守稳定型",
                "summary": "波动相对低，适合弱市防守和仓位承接，但弹性通常不高。",
            }
        if trend >= 66 and volatility_risk >= 72:
            return {
                "type": "high_beta_trend",
                "label": "高波动趋势型",
                "summary": "趋势分较强，但波动和情绪扰动也高，适合按触发位跟随，不适合放任满仓。",
            }
        if trend >= 68 and market_fit >= 55:
            return {
                "type": "trend_following",
                "label": "趋势持有型",
                "summary": "趋势结构较完整，重点看回踩不破和量能是否延续。",
            }
        if reversal >= 68 and volatility_risk >= 58:
            return {
                "type": "reversal_elastic",
                "label": "高弹性反转型",
                "summary": "可能在风格切换时快速反弹，但波动和执行难度也更高。",
            }
        if intraday >= 65 and trend < 62:
            return {
                "type": "intraday_turning",
                "label": "日内转强型",
                "summary": "日内出现承接或弱转强迹象，但中期结构仍需确认。",
            }
        if volatility_risk >= 72:
            return {
                "type": "emotion_high_beta",
                "label": "情绪高波动型",
                "summary": "受情绪和风格切换影响大，容易超涨超跌，不适合无预案满仓。",
            }
        return {
            "type": "balanced_rotation",
            "label": "均衡轮动型",
            "summary": "没有单一维度特别突出，适合和持仓池横向比较后再决策。",
        }

    def _execution_focus(
        self,
        profile_type: str,
        intraday: dict[str, Any],
        volatility_risk: int,
        market_fit: int,
    ) -> list[str]:
        focus: list[str] = []
        if profile_type in {"reversal_elastic", "intraday_turning"}:
            focus.append(f"反转确认位：{intraday.get('watch_price') or '-'}，重新站稳前不把下跌当抄底机会。")
            focus.append(f"失效位：{intraday.get('risk_price') or '-'}，跌破后先防止继续下探。")
        if profile_type == "trend_following":
            focus.append(f"启动观察位：{intraday.get('breakout_price') or '-'}，放量突破才提高进攻优先级。")
        if profile_type == "high_beta_trend":
            focus.append(f"趋势延续看 {intraday.get('breakout_price') or '-'}，但冲高回落时优先保护利润。")
            focus.append(f"回落防守看 {intraday.get('risk_price') or '-'}，跌破后不要按普通趋势票硬扛。")
        if volatility_risk >= 70:
            focus.append("波动风险偏高，适合分批和触发式交易，不适合临时满仓赌方向。")
        if market_fit < 45:
            focus.append("当前不完全顺市场主风格，个股再强也降低追高优先级。")
        return focus or ["按现有交易预案执行，等待日内信号进一步明确。"]

    def _comparison_notes(self, style: str, stability: int, reversal: int, volatility_risk: int) -> list[str]:
        if style == "defensive":
            return ["更像银行/高股息/低波动品种：稳定性优先，收益弹性通常不是优势。"]
        if style == "growth":
            return ["更像科技/题材品种：弹性和情绪敏感度高，风格切换时反应更快。"]
        if style == "cyclical":
            return ["更像周期/政策弹性品种：行情来得快，分歧也会更剧烈。"]
        if reversal > stability and volatility_risk >= 60:
            return ["这类票不能只看总分，应按高弹性反转票管理仓位和触发条件。"]
        return ["画像相对均衡，适合用来和持仓池做机会成本比较。"]

    def _support_signal(self, state_code: str, low: float, risk_price: float | None) -> str:
        if state_code in {"bottom_rebound", "supporting"}:
            return f"低点 {low:.2f} 附近有承接迹象，失效参考 {risk_price:.2f}。" if risk_price else f"低点 {low:.2f} 附近有承接迹象。"
        if state_code in {"fade", "weak_down"}:
            return "承接不足，先观察是否继续下探。"
        return "承接不明显，等待重新站稳关键位。"

    def _reversal_signal(self, state_code: str, watch_price: float | None, ma5: float | None) -> str:
        price = watch_price or ma5
        if state_code in {"bottom_rebound", "supporting"}:
            return f"重新站稳 {price:.2f} 且量能不萎缩，可视为弱转强确认。" if price else "重新站稳开盘价或短均线，可视为弱转强确认。"
        return f"需要先站回 {price:.2f} 才能提升反转可信度。" if price else "需要先站回开盘价或短均线。"

    def _breakout_signal(self, state_code: str, breakout_price: float, volume_ratio: float | None) -> str:
        if state_code == "strong_push":
            return f"突破 {breakout_price:.2f} 后若量能维持，可继续看启动延续。"
        if volume_ratio and volume_ratio < 0.8:
            return f"突破 {breakout_price:.2f} 需要补量，否则容易是假突破。"
        return f"突破/接近 {breakout_price:.2f} 后看是否放量不回落。"

    def _intraday_evidence(
        self,
        day_position: float,
        low_rebound_pct: float | None,
        high_pullback_pct: float | None,
        open_change_pct: float | None,
        volume_ratio: float | None,
    ) -> list[str]:
        evidence = [f"现价位于日内区间约 {day_position * 100:.0f}% 位置。"]
        if low_rebound_pct is not None:
            evidence.append(f"较日内低点回升 {low_rebound_pct:.2f}%。")
        if high_pullback_pct is not None:
            evidence.append(f"较日内高点回落 {abs(high_pullback_pct):.2f}%。")
        if open_change_pct is not None:
            evidence.append(f"相对开盘价 {open_change_pct:+.2f}%。")
        if volume_ratio is not None:
            evidence.append(f"成交量约为近 20 日均量 {volume_ratio:.2f} 倍。")
        return evidence

    def _metric(self, key: str, label: str, score: int, hint: str) -> dict[str, Any]:
        return {"key": key, "label": label, "score": score, "hint": hint}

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

    def _max(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.max()) if len(values) else None

    def _min(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.min()) if len(values) else None

    def _round(self, value: float | None) -> float | None:
        return round(value, 2) if value is not None else None

    def _first_number(self, values: list[object]) -> float | None:
        for value in values:
            try:
                if value is not None:
                    return float(value)
            except (TypeError, ValueError):
                continue
        return None

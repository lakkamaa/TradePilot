from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import pandas as pd

from tradepilot.models import MarketQuote, MarketStatus, Position, ScoreBreakdown


@dataclass
class PriceContext:
    high20: float | None = None
    low20: float | None = None
    high60: float | None = None
    low60: float | None = None
    ma5: float | None = None
    ma20: float | None = None
    avg_amplitude20: float | None = None


class ExpectationBuilder:
    def __init__(self, account_equity: float) -> None:
        self.account_equity = account_equity if account_equity > 0 else 100000.0

    def build(
        self,
        quote: MarketQuote,
        history: pd.DataFrame | None,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        trade_plan: dict[str, Any],
        theme_analysis: dict[str, Any] | None,
    ) -> dict[str, Any]:
        current = quote.current_price
        if current is None or current <= 0:
            return {
                "summary": "行情数据不足，无法估算收益风险。",
                "payoff_grade": "D",
                "decision_label": "暂停",
                "win_probability": None,
                "expected_return_pct": None,
                "expected_loss_pct": None,
                "risk_reward_ratio": None,
                "scenarios": [],
                "time_layers": [],
                "key_logic": ["当前价格缺失，预期收益和风险都不能可靠估算。"],
            }

        context = self._price_context(history)
        stop_loss = self._float(trade_plan.get("stop_loss_price")) or score.stop_loss_price or current * 0.97
        take_profit_prices = trade_plan.get("take_profit_prices") or score.take_profit_prices or []
        first_target = self._float(take_profit_prices[0]) if take_profit_prices else current * 1.05
        second_target = self._float(take_profit_prices[1]) if len(take_profit_prices) > 1 else current * 1.1
        stop_loss = min(stop_loss, current * 0.995)
        first_target = max(first_target, current * 1.01)

        upside_pct = (first_target - current) / current * 100
        stretch_upside_pct = (second_target - current) / current * 100 if second_target else upside_pct
        downside_pct = max((current - stop_loss) / current * 100, 0.5)
        risk_reward_ratio = upside_pct / downside_pct if downside_pct > 0 else None

        win_probability = self._win_probability(score, market_status, theme_analysis)
        loss_probability = self._loss_probability(score, market_status, theme_analysis)
        if win_probability + loss_probability > 0.88:
            scale = 0.88 / (win_probability + loss_probability)
            win_probability *= scale
            loss_probability *= scale
        side_probability = max(0.0, 1 - win_probability - loss_probability)

        side_return_pct = self._side_return(current, context)
        expected_return_pct = (
            win_probability * upside_pct
            + side_probability * side_return_pct
            - loss_probability * downside_pct
        )
        payoff_grade = self._payoff_grade(expected_return_pct, risk_reward_ratio, win_probability, score.risk_score)
        decision_label = self._decision_label(payoff_grade, score, position)
        holding_code, holding_period = self._holding_period(theme_analysis)
        position_zone_pct, position_zone_label = self._position_zone(current, context)
        style_label = self._style_label(theme_analysis)
        volatility_label = self._volatility_label(context.avg_amplitude20)
        capital_fit = self._capital_fit(current, trade_plan)

        scenarios = [
            {
                "name": "顺势兑现",
                "probability": round(win_probability, 2),
                "target_price": round(first_target, 2),
                "return_pct": round(upside_pct, 2),
                "trigger": "站稳关键均线，量价不背离，且市场没有明显转弱。",
                "action": "靠近第一目标先兑现部分，剩余仓位用移动止盈跟随。",
            },
            {
                "name": "震荡拉扯",
                "probability": round(side_probability, 2),
                "target_price": round(current * (1 + side_return_pct / 100), 2),
                "return_pct": round(side_return_pct, 2),
                "trigger": "价格围绕成本或均线反复，方向和量能没有进一步确认。",
                "action": "持仓不扩大；若做 T，只在卖出后回踩不破再接回。",
            },
            {
                "name": "破位止损",
                "probability": round(loss_probability, 2),
                "target_price": round(stop_loss, 2),
                "return_pct": round(-downside_pct, 2),
                "trigger": f"有效跌破 {stop_loss:.2f}，或放量下跌后反抽无法收回。",
                "action": "先降风险；重新站回关键位后再重新评估，不急于摊低成本。",
            },
        ]

        key_logic = self._key_logic(
            market_status=market_status,
            theme_analysis=theme_analysis,
            position_zone_label=position_zone_label,
            volatility_label=volatility_label,
            risk_reward_ratio=risk_reward_ratio,
            expected_return_pct=expected_return_pct,
        )

        rr_text = f"{risk_reward_ratio:.2f}" if risk_reward_ratio is not None else "-"
        return {
            "summary": (
                f"预期收益 {expected_return_pct:.2f}%，赔率 "
                f"{rr_text}，"
                f"更适合按 {holding_period} 预案执行。"
            ),
            "payoff_grade": payoff_grade,
            "decision_label": decision_label,
            "win_probability": round(win_probability, 2),
            "expected_return_pct": round(expected_return_pct, 2),
            "expected_loss_pct": round(-downside_pct, 2),
            "upside_pct": round(upside_pct, 2),
            "stretch_upside_pct": round(stretch_upside_pct, 2),
            "downside_pct": round(downside_pct, 2),
            "risk_reward_ratio": round(risk_reward_ratio, 2) if risk_reward_ratio is not None else None,
            "holding_period_code": holding_code,
            "holding_period": holding_period,
            "position_zone_pct": position_zone_pct,
            "position_zone_label": position_zone_label,
            "volatility_label": volatility_label,
            "style_label": style_label,
            "capital_fit": capital_fit,
            "scenarios": scenarios,
            "time_layers": self._time_layers(holding_period, stop_loss, first_target),
            "key_logic": key_logic,
        }

    def _win_probability(
        self,
        score: ScoreBreakdown,
        market_status: MarketStatus,
        theme_analysis: dict[str, Any] | None,
    ) -> float:
        sustainability = self._float((theme_analysis or {}).get("sustainability_score")) or 50
        cycle_stage = str((theme_analysis or {}).get("cycle_stage") or "")
        market_adjust = {"strong": 0.07, "neutral": 0.02, "weak": -0.05, "very_weak": -0.1}.get(
            market_status.mood,
            -0.02,
        )
        cycle_adjust = {
            "multi_week_trend": 0.07,
            "trend_pullback": 0.05,
            "early_trend": 0.03,
            "acceleration": 0.02,
            "event_spike": -0.07,
            "breakdown": -0.12,
        }.get(cycle_stage, 0)
        value = (
            0.34
            + score.opportunity_score / 210
            - score.risk_score / 260
            + (sustainability - 50) / 320
            + market_adjust
            + cycle_adjust
        )
        return self._clamp(value, 0.18, 0.76)

    def _loss_probability(
        self,
        score: ScoreBreakdown,
        market_status: MarketStatus,
        theme_analysis: dict[str, Any] | None,
    ) -> float:
        sustainability = self._float((theme_analysis or {}).get("sustainability_score")) or 50
        cycle_stage = str((theme_analysis or {}).get("cycle_stage") or "")
        market_adjust = {"strong": -0.04, "neutral": 0, "weak": 0.06, "very_weak": 0.12}.get(
            market_status.mood,
            0.04,
        )
        cycle_adjust = {
            "event_spike": 0.07,
            "breakdown": 0.14,
            "weak_rebound": 0.06,
            "multi_week_trend": -0.04,
            "trend_pullback": -0.02,
        }.get(cycle_stage, 0)
        value = (
            0.2
            + score.risk_score / 230
            - score.opportunity_score / 360
            - (sustainability - 50) / 420
            + market_adjust
            + cycle_adjust
        )
        return self._clamp(value, 0.12, 0.62)

    def _side_return(self, current: float, context: PriceContext) -> float:
        if context.ma5 and context.ma20:
            center = (context.ma5 + context.ma20) / 2
            return self._clamp((center - current) / current * 100, -1.2, 1.2)
        return 0.0

    def _payoff_grade(
        self,
        expected_return_pct: float,
        risk_reward_ratio: float | None,
        win_probability: float,
        risk_score: int,
    ) -> str:
        rr = risk_reward_ratio or 0
        if expected_return_pct >= 2.2 and rr >= 1.6 and win_probability >= 0.55 and risk_score <= 55:
            return "A"
        if expected_return_pct >= 0.8 and rr >= 1.15 and risk_score <= 68:
            return "B"
        if expected_return_pct >= -0.3 and rr >= 0.8:
            return "C"
        return "D"

    def _decision_label(self, grade: str, score: ScoreBreakdown, position: Position | None) -> str:
        if score.risk_score >= 75:
            return "先降风险"
        if grade == "A":
            return "值得优先配置" if not position else "可继续持有"
        if grade == "B":
            return "可交易但等触发"
        if grade == "C":
            return "赔率一般，适合观察或做 T"
        return "不值得新增风险"

    def _holding_period(self, theme_analysis: dict[str, Any] | None) -> tuple[str, str]:
        horizon = str((theme_analysis or {}).get("cycle_horizon") or "")
        labels = {
            "short_hot": "1-3 个交易日",
            "swing": "3-10 个交易日",
            "multi_week": "2-6 周",
            "risk_resolution": "等待修复后再定周期",
            "unclear": "1-5 个交易日观察",
        }
        return (horizon or "unclear", labels.get(horizon, "1-5 个交易日观察"))

    def _position_zone(self, current: float, context: PriceContext) -> tuple[float | None, str]:
        if context.high20 is None or context.low20 is None or context.high20 <= context.low20:
            return (None, "位置不明")
        pct = (current - context.low20) / (context.high20 - context.low20)
        pct = self._clamp(pct, 0.0, 1.0)
        if pct >= 0.85:
            label = "20 日高位区"
        elif pct >= 0.65:
            label = "20 日中高位"
        elif pct <= 0.2:
            label = "20 日低位区"
        elif pct <= 0.4:
            label = "20 日中低位"
        else:
            label = "20 日中位震荡"
        return (round(pct, 2), label)

    def _style_label(self, theme_analysis: dict[str, Any] | None) -> str:
        themes = set(str(item) for item in (theme_analysis or {}).get("themes", []))
        if themes & {"银行", "高股息"}:
            return "防守/低波动"
        if themes & {"房地产", "有色金属", "铝", "铜加工"}:
            return "周期/政策弹性"
        if themes & {"机器人", "电子材料", "消费电子", "光学光电子", "光电显示"}:
            return "成长题材/高弹性"
        return "普通短线"

    def _volatility_label(self, avg_amplitude20: float | None) -> str:
        if avg_amplitude20 is None:
            return "波动不明"
        if avg_amplitude20 >= 8:
            return "高波动"
        if avg_amplitude20 >= 4.5:
            return "中高波动"
        if avg_amplitude20 >= 2.5:
            return "中等波动"
        return "低波动"

    def _capital_fit(self, current: float, trade_plan: dict[str, Any]) -> dict[str, Any]:
        one_lot_value = current * 100
        full_lots = math.floor(self.account_equity / one_lot_value) if one_lot_value > 0 else 0
        rotation_pct = self._float(trade_plan.get("rotation_position_pct"))
        if rotation_pct is None:
            rotation_pct = self._float(trade_plan.get("max_position_pct")) or 0
        risk_pct = self._float(trade_plan.get("risk_position_pct"))
        if risk_pct is None:
            risk_pct = self._float(trade_plan.get("max_position_pct")) or 0
        suggested_lots = math.floor((self.account_equity * rotation_pct) / one_lot_value) if one_lot_value > 0 else 0
        risk_lots = math.floor((self.account_equity * risk_pct) / one_lot_value) if one_lot_value > 0 else 0
        return {
            "account_equity": round(self.account_equity, 2),
            "one_lot_value": round(one_lot_value, 2),
            "full_position_lots": full_lots,
            "full_position_quantity": full_lots * 100,
            "rotation_position_pct": round(rotation_pct, 4),
            "rotation_lots": suggested_lots,
            "rotation_quantity": suggested_lots * 100,
            "risk_position_pct": round(risk_pct, 4),
            "risk_lots": risk_lots,
            "risk_quantity": risk_lots * 100,
        }

    def _time_layers(self, holding_period: str, stop_loss: float, first_target: float) -> list[dict[str, str]]:
        return [
            {
                "timeframe": "日内",
                "focus": "买点和情绪确认",
                "condition": "冲高回落或分时转弱时不加仓，尾盘仍能站稳才提高优先级。",
                "action": "已卖出的做 T 仓，只有回踩不破并重新放量时接回。",
            },
            {
                "timeframe": "次日",
                "focus": "兑现预案",
                "condition": f"低开跌破 {stop_loss:.2f} 或高开冲高回落。",
                "action": "先降风险；若强势站稳，则继续看第一目标。",
            },
            {
                "timeframe": holding_period,
                "focus": "回报周期",
                "condition": f"持续站稳结构并向 {first_target:.2f} 推进。",
                "action": "接近目标分批兑现，不能把短线情绪当成长周期持有。",
            },
        ]

    def _key_logic(
        self,
        market_status: MarketStatus,
        theme_analysis: dict[str, Any] | None,
        position_zone_label: str,
        volatility_label: str,
        risk_reward_ratio: float | None,
        expected_return_pct: float,
    ) -> list[str]:
        theme = theme_analysis or {}
        logic = [
            f"大盘：{market_status.mood_label}，先决定进攻仓还是防守轮动仓。",
            f"方向：{theme.get('primary_theme', '未识别')}，阶段为{theme.get('cycle_stage_label', '不明')}，持续性 {theme.get('sustainability_score', '-')}/100。",
            f"位置：{position_zone_label}，{volatility_label}；同样是震荡，高位高波动比低位低波动更需要减仓纪律。",
        ]
        if risk_reward_ratio is not None:
            logic.append(f"赔率：第一目标相对止损约 {risk_reward_ratio:.2f} 倍，期望值 {expected_return_pct:.2f}%。")
        if theme.get("message_assessment"):
            logic.append(str(theme["message_assessment"].get("impact") or "消息面暂未形成独立确认。"))
        return logic

    def _price_context(self, history: pd.DataFrame | None) -> PriceContext:
        if history is None or history.empty or "收盘" not in history.columns:
            return PriceContext()
        close = pd.to_numeric(history["收盘"], errors="coerce").dropna()
        high = pd.to_numeric(history.get("最高"), errors="coerce").dropna() if "最高" in history else close
        low = pd.to_numeric(history.get("最低"), errors="coerce").dropna() if "最低" in history else close
        amplitude = (
            pd.to_numeric(history.get("振幅"), errors="coerce").dropna()
            if "振幅" in history
            else pd.Series(dtype=float)
        )
        return PriceContext(
            high20=self._series_max(high.tail(20)),
            low20=self._series_min(low.tail(20)),
            high60=self._series_max(high.tail(60)),
            low60=self._series_min(low.tail(60)),
            ma5=self._series_mean(close.tail(5)),
            ma20=self._series_mean(close.tail(20)),
            avg_amplitude20=self._series_mean(amplitude.tail(20)) if not amplitude.empty else None,
        )

    def _series_mean(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.mean()) if len(values) else None

    def _series_max(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.max()) if len(values) else None

    def _series_min(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.min()) if len(values) else None

    def _float(self, value: object) -> float | None:
        try:
            if value in (None, "", "-"):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

    def _clamp(self, value: float, minimum: float, maximum: float) -> float:
        return max(minimum, min(maximum, value))

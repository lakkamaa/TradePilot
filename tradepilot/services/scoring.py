from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from tradepilot.models import MarketQuote, Position, ScoreBreakdown


@dataclass
class HistoryIndicators:
    close: float | None = None
    ma5: float | None = None
    ma10: float | None = None
    ma20: float | None = None
    ret5: float | None = None
    ret20: float | None = None
    volume_ratio5: float | None = None
    high20: float | None = None
    low20: float | None = None
    avg_amplitude20: float | None = None


class StockScorer:
    def score(self, quote: MarketQuote, history: pd.DataFrame | None, position: Position | None = None) -> ScoreBreakdown:
        indicators = self._indicators(quote, history)
        current = quote.current_price or indicators.close
        opportunity = 45
        risk = 30
        reasons: list[str] = []
        risk_flags: list[str] = []

        if current is None:
            return ScoreBreakdown(
                opportunity_score=0,
                risk_score=80,
                rating="数据不足",
                action="WATCH",
                reasons=["当前行情缺失，暂不生成交易建议"],
                risk_flags=["DATA_MISSING"],
                no_trade_condition="行情数据缺失时不交易",
            )

        if indicators.ma5 and current > indicators.ma5:
            opportunity += 8
            reasons.append("现价站上 5 日均线，短线趋势尚可")
        elif indicators.ma5:
            risk += 8
            risk_flags.append("BELOW_MA5")

        if indicators.ma10 and current > indicators.ma10:
            opportunity += 7
            reasons.append("现价站上 10 日均线")
        elif indicators.ma10:
            risk += 10
            risk_flags.append("BELOW_MA10")

        if indicators.ma20 and current > indicators.ma20:
            opportunity += 8
            reasons.append("现价站上 20 日均线，中短期结构未明显破坏")
        elif indicators.ma20:
            risk += 15
            risk_flags.append("BELOW_MA20")

        if indicators.ret5 is not None:
            if indicators.ret5 > 8:
                opportunity += 4
                risk += 10
                risk_flags.append("SHORT_TERM_RISE_FAST")
                reasons.append("近 5 日涨幅偏高，存在追高风险")
            elif indicators.ret5 > 2:
                opportunity += 6
                reasons.append("近 5 日表现强于普通震荡")
            elif indicators.ret5 < -5:
                risk += 10
                risk_flags.append("SHORT_TERM_WEAK")

        if quote.pct_change is not None:
            if quote.pct_change > 3:
                opportunity += 4
                risk += 6
                reasons.append("当日涨幅较大，买点需要更谨慎")
            elif quote.pct_change < -3:
                risk += 10
                risk_flags.append("INTRADAY_DROP")

        if indicators.volume_ratio5 is not None:
            if quote.pct_change and quote.pct_change > 0 and indicators.volume_ratio5 > 1.2:
                opportunity += 6
                reasons.append("上涨伴随成交量放大")
            elif indicators.volume_ratio5 > 2 and quote.pct_change is not None and quote.pct_change < 1:
                risk += 8
                risk_flags.append("HIGH_VOLUME_NO_PRICE")

        if indicators.high20 and current >= indicators.high20 * 0.97:
            opportunity += 3
            risk += 7
            risk_flags.append("NEAR_20D_HIGH")

        if indicators.ma5 and current > indicators.ma5 * 1.08:
            risk += 14
            risk_flags.append("CHASE_HIGH_DISTANCE")

        if indicators.avg_amplitude20 and indicators.avg_amplitude20 > 7:
            risk += 10
            risk_flags.append("HIGH_VOLATILITY")

        if position:
            profit_pct = (current - position.cost_price) / position.cost_price * 100
            if profit_pct > 5:
                reasons.append("持仓已有一定浮盈，可考虑移动止盈")
            elif profit_pct < -4:
                risk += 12
                risk_flags.append("POSITION_LOSS_OVER_4")

        opportunity = self._clamp(opportunity)
        risk = self._clamp(risk)
        rating, action = self._decision(opportunity, risk, bool(position))
        plan_prices = self._plan_prices(current, indicators, position)

        if not reasons:
            reasons.append("指标处于中性区间，适合继续观察而非主动追买")

        return ScoreBreakdown(
            opportunity_score=opportunity,
            risk_score=risk,
            rating=rating,
            action=action,
            reasons=reasons,
            risk_flags=sorted(set(risk_flags)),
            stop_loss_price=plan_prices["stop_loss_price"],
            take_profit_prices=plan_prices["take_profit_prices"],
            no_trade_condition=plan_prices["no_trade_condition"],
            add_position_condition=plan_prices["add_position_condition"],
            reduce_position_condition=plan_prices["reduce_position_condition"],
        )

    def _decision(self, opportunity: int, risk: int, is_holding: bool) -> tuple[str, str]:
        if risk >= 75:
            return ("高风险", "REDUCE" if is_holding else "WATCH")
        if risk >= 62 and opportunity < 70:
            return ("谨慎观察", "REDUCE" if is_holding else "WATCH")
        if opportunity >= 75 and risk <= 55:
            return ("积极关注", "HOLD" if is_holding else "SWITCH_CANDIDATE")
        if opportunity >= 65 and risk <= 65:
            return ("谨慎关注", "HOLD" if is_holding else "WATCH")
        if is_holding and opportunity < 50 and risk > 55:
            return ("转弱预警", "REDUCE")
        return ("中性", "HOLD" if is_holding else "WATCH")

    def _plan_prices(
        self,
        current: float,
        indicators: HistoryIndicators,
        position: Position | None,
    ) -> dict[str, object]:
        technical_stop = min(
            [value for value in [indicators.ma10, indicators.ma20, current * 0.97] if value is not None],
            default=current * 0.97,
        )
        if position:
            cost_stop = position.cost_price * 0.96
            stop_loss = max(min(technical_stop, current * 0.97), cost_stop)
        else:
            stop_loss = technical_stop

        return {
            "stop_loss_price": round(stop_loss, 2),
            "take_profit_prices": [round(current * 1.05, 2), round(current * 1.1, 2)],
            "no_trade_condition": "放量冲高回落、跌破 5 日线或市场情绪转弱时不追买",
            "add_position_condition": "回踩关键均线后重新走强，且总仓位未超过市场状态上限",
            "reduce_position_condition": "跌破止损价、放量滞涨或冲高回落时减仓",
        }

    def _indicators(self, quote: MarketQuote, history: pd.DataFrame | None) -> HistoryIndicators:
        if history is None or history.empty or "收盘" not in history.columns:
            return HistoryIndicators(close=quote.current_price)

        data = history.copy()
        close = pd.to_numeric(data["收盘"], errors="coerce")
        volume = pd.to_numeric(data.get("成交量"), errors="coerce") if "成交量" in data else None
        amplitude = pd.to_numeric(data.get("振幅"), errors="coerce") if "振幅" in data else None

        latest_close = quote.current_price or self._last(close)
        ma5 = self._mean(close.tail(5))
        ma10 = self._mean(close.tail(10))
        ma20 = self._mean(close.tail(20))

        volume_ratio5 = None
        if volume is not None and len(volume.dropna()) >= 6:
            recent = self._last(volume)
            avg5 = self._mean(volume.tail(6).head(5))
            if recent and avg5:
                volume_ratio5 = recent / avg5

        return HistoryIndicators(
            close=latest_close,
            ma5=ma5,
            ma10=ma10,
            ma20=ma20,
            ret5=self._return(close, 5, latest_close),
            ret20=self._return(close, 20, latest_close),
            volume_ratio5=volume_ratio5,
            high20=float(pd.to_numeric(data["最高"], errors="coerce").tail(20).max()) if "最高" in data else None,
            low20=float(pd.to_numeric(data["最低"], errors="coerce").tail(20).min()) if "最低" in data else None,
            avg_amplitude20=self._mean(amplitude.tail(20)) if amplitude is not None else None,
        )

    def _return(self, close: pd.Series, days: int, latest_close: float | None) -> float | None:
        values = close.dropna()
        if latest_close is None or len(values) <= days:
            return None
        base = float(values.iloc[-days - 1])
        if base == 0:
            return None
        return (latest_close - base) / base * 100

    def _last(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.iloc[-1]) if len(values) else None

    def _mean(self, values: pd.Series) -> float | None:
        values = values.dropna()
        return float(values.mean()) if len(values) else None

    def _clamp(self, value: int) -> int:
        return max(0, min(100, int(round(value))))


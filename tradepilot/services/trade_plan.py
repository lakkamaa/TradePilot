from __future__ import annotations

from tradepilot.models import MarketQuote, MarketStatus, Position, ScoreBreakdown


RISK_LABELS = {
    "BELOW_MA5": "跌破 5 日均线",
    "BELOW_MA10": "跌破 10 日均线",
    "BELOW_MA20": "跌破 20 日均线",
    "SHORT_TERM_RISE_FAST": "短期涨幅偏快",
    "SHORT_TERM_WEAK": "短期走势偏弱",
    "INTRADAY_DROP": "日内跌幅偏大",
    "HIGH_VOLUME_NO_PRICE": "放量但价格未跟随",
    "NEAR_20D_HIGH": "接近 20 日高位",
    "CHASE_HIGH_DISTANCE": "偏离均线较远",
    "HIGH_VOLATILITY": "波动率偏高",
    "POSITION_LOSS_OVER_4": "持仓亏损超过 4%",
    "DATA_MISSING": "行情数据不足",
}


class TradePlanBuilder:
    def __init__(self, account_equity: float, refresh_times: list[str]) -> None:
        self.account_equity = account_equity if account_equity > 0 else 100000.0
        self.refresh_times = refresh_times

    def build(
        self,
        quote: MarketQuote,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
    ) -> dict[str, object]:
        current_price = quote.current_price
        buy_allowed = self._buy_allowed(current_price, score, market_status)
        plan_type = self._plan_type(current_price, score, position, market_status, buy_allowed)
        max_position_pct = self._max_position_pct(current_price, score, position, market_status, buy_allowed)
        current_position_value = self._position_value(current_price, position)
        current_position_pct = (
            round(current_position_value / self.account_equity, 4)
            if current_position_value is not None and self.account_equity > 0
            else None
        )
        rotation_position_pct = self._rotation_position_pct(score, position, market_status, buy_allowed, max_position_pct)
        profit_pct = self._profit_pct(current_price, position)
        stop_loss_price = score.stop_loss_price
        take_profit_prices = score.take_profit_prices or self._fallback_take_profit(current_price)
        trailing_stop_price = self._trailing_stop(current_price, stop_loss_price, profit_pct, position)
        full_position_allowed = self._full_position_allowed(score, market_status, buy_allowed)
        position_warning = self._position_warning(current_position_pct, max_position_pct, position)

        return {
            "version": "v0.1-plan-2026-05-27",
            "plan_type": plan_type,
            "plan_label": self._plan_label(plan_type),
            "stance": self._stance(score, market_status, position),
            "primary_action": self._primary_action(
                current_price=current_price,
                score=score,
                position=position,
                market_status=market_status,
                buy_allowed=buy_allowed,
                position_warning=position_warning,
                profit_pct=profit_pct,
            ),
            "current_price": current_price,
            "cost_price": position.cost_price if position else None,
            "profit_pct": round(profit_pct, 2) if profit_pct is not None else None,
            "current_position_value": round(current_position_value, 2) if current_position_value is not None else None,
            "current_position_pct": current_position_pct,
            "target_position_pct": max_position_pct,
            "max_position_pct": max_position_pct,
            "max_position_value": round(self.account_equity * max_position_pct, 2),
            "risk_position_pct": max_position_pct,
            "rotation_position_pct": rotation_position_pct,
            "rotation_position_value": round(self.account_equity * rotation_position_pct, 2),
            "position_mode_label": "小资金满仓轮动",
            "position_guidance": self._position_guidance(max_position_pct, rotation_position_pct, market_status),
            "market_mood": market_status.mood,
            "market_mood_label": market_status.mood_label,
            "market_total_position_limit": market_status.recommended_total_position_pct,
            "market_single_position_limit": market_status.recommended_single_position_pct,
            "stop_loss_price": stop_loss_price,
            "take_profit_prices": take_profit_prices,
            "trailing_stop_price": trailing_stop_price,
            "invalid_condition": self._invalid_condition(stop_loss_price, market_status),
            "entry_plan": self._entry_plan(max_position_pct, buy_allowed, position, market_status),
            "hold_plan": self._hold_plan(position, profit_pct, market_status),
            "add_position_condition": self._add_condition(score, max_position_pct, market_status, position),
            "reduce_position_condition": self._reduce_condition(score, stop_loss_price, market_status),
            "take_profit_plan": self._take_profit_plan(take_profit_prices, trailing_stop_price),
            "stop_loss_plan": self._stop_loss_plan(stop_loss_price, position),
            "t_plan": self._t_plan(position, stop_loss_price),
            "no_trade_conditions": self._no_trade_conditions(quote, score, position, market_status),
            "trigger_cards": self._trigger_cards(
                score=score,
                position=position,
                market_status=market_status,
                stop_loss_price=stop_loss_price,
                take_profit_prices=take_profit_prices,
                trailing_stop_price=trailing_stop_price,
                max_position_pct=max_position_pct,
                buy_allowed=buy_allowed,
            ),
            "risk_controls": self._risk_controls(max_position_pct, market_status, full_position_allowed),
            "next_checkpoints": self._next_checkpoints(),
            "position_warning": position_warning,
            "full_position_allowed": full_position_allowed,
            "full_position_requires_second_confirm": True,
        }

    def _plan_type(
        self,
        current_price: float | None,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        buy_allowed: bool,
    ) -> str:
        if current_price is None:
            return "no_data"
        if position:
            if score.action in {"REDUCE", "EXIT"} or score.risk_score >= 70:
                return "reduce"
            if score.opportunity_score >= 75 and score.risk_score <= 55 and market_status.mood not in {"very_weak"}:
                return "hold_or_add"
            return "hold"
        if score.action == "SWITCH_CANDIDATE" and buy_allowed:
            return "candidate"
        return "watch"

    def _plan_label(self, plan_type: str) -> str:
        labels = {
            "no_data": "数据不足",
            "reduce": "减仓/降风险",
            "hold_or_add": "持有或小幅加仓",
            "hold": "按预案持有",
            "candidate": "候选买入",
            "watch": "观察等待",
        }
        return labels.get(plan_type, plan_type)

    def _stance(self, score: ScoreBreakdown, market_status: MarketStatus, position: Position | None) -> str:
        if market_status.mood == "very_weak":
            return "防守优先"
        if score.risk_score >= 70:
            return "先降风险"
        if market_status.mood == "weak":
            return "小仓试错" if not position else "持仓防守"
        if score.opportunity_score >= 75 and score.risk_score <= 55:
            return "可进攻但需确认"
        return "观察等待"

    def _buy_allowed(
        self,
        current_price: float | None,
        score: ScoreBreakdown,
        market_status: MarketStatus,
    ) -> bool:
        if current_price is None or score.risk_score >= 70:
            return False
        if market_status.mood == "very_weak" and score.opportunity_score < 85:
            return False
        if market_status.mood == "weak" and (score.opportunity_score < 78 or score.risk_score > 50):
            return False
        return score.opportunity_score >= 65 and score.risk_score <= 65

    def _max_position_pct(
        self,
        current_price: float | None,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        buy_allowed: bool,
    ) -> float:
        if current_price is None:
            return 0.0

        if score.risk_score >= 75:
            base = 0.15 if position else 0.0
        elif score.risk_score >= 65:
            base = 0.25 if position else 0.0
        elif score.opportunity_score >= 80 and score.risk_score <= 45:
            base = 1.0
        elif score.opportunity_score >= 75 and score.risk_score <= 55:
            base = 0.6
        elif score.opportunity_score >= 65 and score.risk_score <= 65:
            base = 0.35
        else:
            base = 0.2 if position else 0.0

        if not position and not buy_allowed:
            base = 0.0

        return round(max(0.0, min(base, market_status.recommended_single_position_pct)), 4)

    def _rotation_position_pct(
        self,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        buy_allowed: bool,
        risk_position_pct: float,
    ) -> float:
        if score.risk_score >= 75:
            return risk_position_pct
        if market_status.mood == "strong" and score.opportunity_score >= 70 and score.risk_score <= 60:
            return max(risk_position_pct, 0.8)
        if market_status.mood == "neutral" and score.opportunity_score >= 68 and score.risk_score <= 62:
            return max(risk_position_pct, 0.65)
        if market_status.mood == "weak":
            if position and score.risk_score <= 55:
                return max(risk_position_pct, 0.45)
            if buy_allowed and score.opportunity_score >= 82 and score.risk_score <= 45:
                return max(risk_position_pct, 0.45)
        if market_status.mood == "very_weak":
            if position and score.opportunity_score >= 85 and score.risk_score <= 40:
                return max(risk_position_pct, 0.35)
        return risk_position_pct

    def _position_value(self, current_price: float | None, position: Position | None) -> float | None:
        if not position:
            return None
        price = current_price or position.cost_price
        return price * position.quantity

    def _profit_pct(self, current_price: float | None, position: Position | None) -> float | None:
        if not position or current_price is None or position.cost_price <= 0:
            return None
        return (current_price - position.cost_price) / position.cost_price * 100

    def _fallback_take_profit(self, current_price: float | None) -> list[float]:
        if current_price is None:
            return []
        return [round(current_price * 1.05, 2), round(current_price * 1.1, 2)]

    def _trailing_stop(
        self,
        current_price: float | None,
        stop_loss_price: float | None,
        profit_pct: float | None,
        position: Position | None,
    ) -> float | None:
        if not position or current_price is None or profit_pct is None or profit_pct < 3:
            return None
        candidates = [current_price * 0.97]
        if stop_loss_price is not None:
            candidates.append(stop_loss_price)
        if profit_pct >= 6:
            candidates.append(position.cost_price * 1.01)
        return round(max(candidates), 2)

    def _full_position_allowed(self, score: ScoreBreakdown, market_status: MarketStatus, buy_allowed: bool) -> bool:
        return (
            buy_allowed
            and market_status.mood in {"strong", "neutral"}
            and score.opportunity_score >= 82
            and score.risk_score <= 45
        )

    def _position_warning(
        self,
        current_position_pct: float | None,
        max_position_pct: float,
        position: Position | None,
    ) -> str | None:
        if not position or current_position_pct is None:
            return None
        if max_position_pct <= 0:
            return "当前不应继续占用仓位，反弹或破位时优先处理。"
        if current_position_pct > max_position_pct + 0.03:
            return "当前持仓占比高于系统建议上限，后续动作优先降到上限以内。"
        return None

    def _primary_action(
        self,
        current_price: float | None,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        buy_allowed: bool,
        position_warning: str | None,
        profit_pct: float | None,
    ) -> str:
        if current_price is None:
            return "行情数据不足，暂停交易，等待数据恢复后重新诊断。"
        if position_warning:
            return position_warning
        if position:
            if score.action in {"REDUCE", "EXIT"} or score.risk_score >= 70:
                return "优先减仓或退出，先把风险降下来，再考虑是否接回。"
            if profit_pct is not None and profit_pct >= 5:
                return "已有浮盈，继续持有强势段，同时用移动止盈保护利润。"
            if market_status.mood in {"weak", "very_weak"}:
                return "弱势市场中先守仓位纪律，盘中冲高优先降风险。"
            return "按预案持有，不因盘中波动随意追涨杀跌。"
        if not buy_allowed:
            return "候选股暂不满足买入条件，先观察，不开新仓。"
        if market_status.mood == "weak":
            return "只允许轻仓试错，盘尾确认仍强再考虑。"
        return "可作为候选买入，但必须先确认止损、仓位和隔日预案。"

    def _invalid_condition(self, stop_loss_price: float | None, market_status: MarketStatus) -> str:
        price_part = f"跌破 {stop_loss_price:.2f}" if stop_loss_price is not None else "跌破关键支撑"
        return f"{price_part}、放量冲高回落，或市场状态转为比当前更弱。当前市场：{market_status.mood_label}。"

    def _entry_plan(
        self,
        max_position_pct: float,
        buy_allowed: bool,
        position: Position | None,
        market_status: MarketStatus,
    ) -> str:
        max_text = self._pct_text(max_position_pct)
        if position:
            return f"已有持仓不追高加仓；只有回踩转强且总仓位低于市场上限时，才考虑补到 {max_text} 以内。"
        if not buy_allowed or max_position_pct <= 0:
            return "暂不新开仓；等待回落、风险分下降或市场情绪改善后重新评估。"
        if market_status.mood == "weak":
            return f"盘尾仍强且未冲高回落时，最多 {max_text} 轻仓试错。"
        return f"盘尾确认趋势仍在、买点未追高时，最多按 {max_text} 建仓。"

    def _hold_plan(self, position: Position | None, profit_pct: float | None, market_status: MarketStatus) -> str:
        if not position:
            return "未持有时不需要持仓计划，重点等待买入触发条件。"
        if profit_pct is None:
            return "行情不足时不扩大仓位，等待数据恢复后复核。"
        if profit_pct >= 6:
            return "浮盈较高，持有剩余强势段；回落触发移动止盈时先锁定利润。"
        if profit_pct <= -4:
            return "亏损已超过短线容忍区间，反抽不强时优先减仓。"
        if market_status.mood in {"weak", "very_weak"}:
            return "弱势市场中以防守为主，冲高不封强或放量滞涨时减仓。"
        return "持仓处于可观察区间，按止损和止盈触发条件执行。"

    def _add_condition(
        self,
        score: ScoreBreakdown,
        max_position_pct: float,
        market_status: MarketStatus,
        position: Position | None,
    ) -> str:
        if max_position_pct <= 0:
            return "当前评分或市场环境不支持加仓。"
        if market_status.mood in {"weak", "very_weak"} and score.opportunity_score < 82:
            return "弱势市场只接受高确定性买点，未明显转强前不加仓。"
        base = score.add_position_condition or "回踩关键均线后重新走强。"
        holder = "持仓" if position else "候选"
        return f"{holder}满足：{base} 仓位必须控制在 {self._pct_text(max_position_pct)} 以内。"

    def _reduce_condition(
        self,
        score: ScoreBreakdown,
        stop_loss_price: float | None,
        market_status: MarketStatus,
    ) -> str:
        base = score.reduce_position_condition or "跌破止损价、放量滞涨或冲高回落时减仓。"
        if stop_loss_price is not None:
            base = f"跌破 {stop_loss_price:.2f} 或 {base}"
        if market_status.mood in {"weak", "very_weak"}:
            return f"{base} 市场偏弱时减仓信号优先级提高。"
        return base

    def _take_profit_plan(self, take_profit_prices: list[float], trailing_stop_price: float | None) -> str:
        if not take_profit_prices:
            return "暂无明确止盈位，先等待行情数据恢复。"
        first = take_profit_prices[0]
        second = take_profit_prices[1] if len(take_profit_prices) > 1 else None
        if second is None:
            return f"接近 {first:.2f} 且冲高回落时，先兑现部分利润。"
        tail = f"；移动止盈参考 {trailing_stop_price:.2f}" if trailing_stop_price is not None else ""
        return f"第一目标 {first:.2f} 可减 1/3，第二目标 {second:.2f} 可再减 1/3{tail}。"

    def _stop_loss_plan(self, stop_loss_price: float | None, position: Position | None) -> str:
        if stop_loss_price is None:
            return "行情数据不足，不做无止损交易。"
        if position:
            return f"有效跌破 {stop_loss_price:.2f} 时先减仓；若反抽无法收回，剩余仓位继续降低。"
        return f"若买入后跌破 {stop_loss_price:.2f}，次日优先处理，不补仓摊低成本。"

    def _t_plan(self, position: Position | None, stop_loss_price: float | None) -> str:
        if position:
            stop_text = f"{stop_loss_price:.2f}" if stop_loss_price is not None else "止损位"
            return (
                f"做 T 只使用已有可卖仓位：冲高回落先卖部分，回踩不破 {stop_text} 且重新走强才接回；"
                "接回数量不得超过卖出数量。"
            )
        return "新开仓受 A 股 T+1 限制，当日买入不能当天卖出，因此不为新买仓设计日内止损卖出。"

    def _no_trade_conditions(
        self,
        quote: MarketQuote,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
    ) -> list[str]:
        conditions = [score.no_trade_condition or "无法定义止损和仓位时不交易。"]
        if quote.current_price is None:
            conditions.append("行情数据不足时不交易。")
        if market_status.mood == "very_weak":
            conditions.append("市场极弱时不主动新开仓，持仓以降风险为主。")
        elif market_status.mood == "weak":
            conditions.append("市场偏弱时不追涨，不做大仓位试错。")
        if score.risk_score >= 70:
            conditions.append("风险分高于 70 时不加仓。")
        if quote.pct_change is not None and quote.pct_change >= 5:
            conditions.append("日内涨幅过大时不盘中追高，只接受回落确认或尾盘确认。")
        risk_text = self._risk_text(score.risk_flags)
        if risk_text:
            conditions.append(f"存在 {risk_text} 时，不把单一利好当作买入理由。")
        if not position:
            conditions.append("新买入股票当日不能卖出，无法接受隔日低开风险时不买。")
        return self._dedupe(conditions)

    def _trigger_cards(
        self,
        score: ScoreBreakdown,
        position: Position | None,
        market_status: MarketStatus,
        stop_loss_price: float | None,
        take_profit_prices: list[float],
        trailing_stop_price: float | None,
        max_position_pct: float,
        buy_allowed: bool,
    ) -> list[dict[str, str]]:
        cards: list[dict[str, str]] = []
        stop_text = f"{stop_loss_price:.2f}" if stop_loss_price is not None else "关键支撑"

        if position:
            cards.append(
                {
                    "priority": "high",
                    "title": "破位处理",
                    "condition": f"有效跌破 {stop_text}，或放量下跌后无法收回。",
                    "action": "先减仓，弱反抽不能重新站回时继续退出。",
                }
            )
            if take_profit_prices:
                cards.append(
                    {
                        "priority": "medium",
                        "title": "冲高止盈",
                        "condition": f"接近 {take_profit_prices[0]:.2f} 后放量滞涨或冲高回落。",
                        "action": "卖出 1/3 到 1/2，剩余仓位用移动止盈跟随。",
                    }
                )
            if trailing_stop_price is not None:
                cards.append(
                    {
                        "priority": "medium",
                        "title": "移动止盈",
                        "condition": f"浮盈后回落跌破 {trailing_stop_price:.2f}。",
                        "action": "优先锁定利润，不把盈利单做成亏损单。",
                    }
                )
            cards.append(
                {
                    "priority": "medium",
                    "title": "做 T 接回",
                    "condition": f"卖出后回踩不破 {stop_text}，分时重新放量走强。",
                    "action": "接回不超过卖出数量，且总仓位不超过预案上限。",
                }
            )
        else:
            cards.append(
                {
                    "priority": "high" if buy_allowed else "medium",
                    "title": "买入触发",
                    "condition": "盘尾仍站稳、未冲高回落，且市场仓位上限允许。",
                    "action": f"最多 {self._pct_text(max_position_pct)} 建仓；若上限为 0，则只观察。",
                }
            )
            cards.append(
                {
                    "priority": "high",
                    "title": "禁止追高",
                    "condition": "日内急拉、接近近期高位、或风险分继续升高。",
                    "action": "不因推荐或短线热度临时满仓买入。",
                }
            )
            cards.append(
                {
                    "priority": "medium",
                    "title": "隔日应对",
                    "condition": f"买入后次日低开并跌破 {stop_text}。",
                    "action": "优先止损或降仓，不补仓摊低成本。",
                }
            )

        if market_status.mood in {"weak", "very_weak"}:
            cards.append(
                {
                    "priority": "high",
                    "title": "市场约束",
                    "condition": f"市场状态为{market_status.mood_label}，指数和广度继续走弱。",
                    "action": "降低总仓位，暂停新增风险暴露。",
                }
            )
        elif score.opportunity_score >= 80 and score.risk_score <= 45:
            cards.append(
                {
                    "priority": "low",
                    "title": "进攻确认",
                    "condition": "市场未转弱，个股趋势继续强于持仓池。",
                    "action": "可提高优先级，但满仓仍需二次确认。",
                }
            )
        return cards

    def _risk_controls(
        self,
        max_position_pct: float,
        market_status: MarketStatus,
        full_position_allowed: bool,
    ) -> list[str]:
        controls = [
            f"单股进攻仓上限：{self._pct_text(max_position_pct)}。",
            f"当前市场建议总仓位上限：{self._pct_text(market_status.recommended_total_position_pct)}。",
            "任何新增买入必须先有止损价、减仓条件和隔日预案。",
        ]
        if full_position_allowed:
            controls.append("理论上可提高仓位，但单股满仓必须二次确认，且不能与市场弱化信号冲突。")
        else:
            controls.append("当前不满足单股满仓条件。")
        return controls

    def _position_guidance(
        self,
        risk_position_pct: float,
        rotation_position_pct: float,
        market_status: MarketStatus,
    ) -> str:
        if market_status.mood in {"weak", "very_weak"}:
            return (
                f"这只票的进攻仓参考 {self._pct_text(risk_position_pct)}；"
                f"若你维持满仓，超过部分更适合放在低波动、防守或低相关品种里，而不是继续加同类高波动票。"
            )
        if rotation_position_pct > risk_position_pct:
            return (
                f"进攻仓参考 {self._pct_text(risk_position_pct)}，"
                f"在走势确认时轮动仓可放宽到 {self._pct_text(rotation_position_pct)}。"
            )
        return f"按进攻仓上限 {self._pct_text(risk_position_pct)} 执行，满仓只在高确定性且有止损预案时考虑。"

    def _next_checkpoints(self) -> list[str]:
        labels = {
            "10:30": "10:30 检查开盘后强弱是否延续",
            "12:00": "12:00 午间复核市场情绪和持仓风险",
            "14:30": "14:30 确认尾盘买卖计划",
        }
        checkpoints = [labels.get(item, f"{item} 复核交易计划") for item in self.refresh_times]
        checkpoints.append("14:50-14:57 执行前二次确认")
        return self._dedupe(checkpoints)

    def _risk_text(self, risk_flags: list[str]) -> str:
        return "、".join(RISK_LABELS.get(item, item) for item in risk_flags)

    def _pct_text(self, value: float | None) -> str:
        if value is None:
            return "-"
        return f"{value * 100:.0f}%"

    def _dedupe(self, items: list[str]) -> list[str]:
        seen: set[str] = set()
        output: list[str] = []
        for item in items:
            if item and item not in seen:
                output.append(item)
                seen.add(item)
        return output

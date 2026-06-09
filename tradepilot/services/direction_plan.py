from __future__ import annotations

from collections import defaultdict
from typing import Any

from tradepilot.models import Diagnosis, MarketStatus


DEFENSIVE_THEMES = {"银行", "高股息"}
CYCLICAL_THEMES = {"房地产", "有色金属", "铝", "铜加工", "能源", "电力"}
GROWTH_THEMES = {"电子材料", "消费电子", "光学光电子", "光电显示", "机器人", "新材料"}


class DirectionPlanner:
    def __init__(self, account_equity: float) -> None:
        self.account_equity = account_equity if account_equity > 0 else 100000.0

    def build(
        self,
        market_status: MarketStatus,
        positions: list[Diagnosis],
        watchlist: list[Diagnosis],
        theme_overview: list[dict[str, Any]],
        market_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        all_items = positions + watchlist
        direction_actions = self._direction_actions(market_status, all_items, theme_overview, market_context)
        recommended_actions = self._recommended_actions(market_status, direction_actions, positions, market_context)
        watch_queue = self._watch_queue(watchlist)

        return {
            "scope": "当前持仓与自选池",
            "market_posture": self._market_posture(market_status),
            "headline": self._headline(market_status, market_context),
            "capital_mode": self._capital_mode(market_status, direction_actions),
            "market_context": self._compact_market_context(market_context),
            "direction_actions": direction_actions,
            "recommended_actions": recommended_actions,
            "avoid_directions": self._avoid_directions(theme_overview),
            "watch_queue": watch_queue,
            "notes": [
                "当前版本不做全市场板块成分股扫描，推荐股票来自持仓和自选池。",
                "弱市仓位建议会拆成进攻仓和防守轮动仓，避免把 3.3 万账户机械压到过低现金仓。",
            ],
        }

    def _direction_actions(
        self,
        market_status: MarketStatus,
        diagnoses: list[Diagnosis],
        theme_overview: list[dict[str, Any]],
        market_context: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        buckets: dict[str, list[Diagnosis]] = defaultdict(list)
        for item in diagnoses:
            theme = str((item.theme_analysis or {}).get("primary_theme") or "未识别")
            buckets[theme].append(item)

        overview_map = {str(item.get("theme")): item for item in theme_overview}
        actions: list[dict[str, Any]] = []
        for theme, items in buckets.items():
            sorted_items = sorted(items, key=self._diagnosis_rank, reverse=True)
            leader = sorted_items[0]
            overview = overview_map.get(theme, {})
            avg_sustainability = self._float(overview.get("avg_sustainability"))
            if avg_sustainability is None:
                avg_sustainability = self._avg(
                    [self._float((item.theme_analysis or {}).get("sustainability_score")) for item in items]
                )
            avg_edge = self._float(overview.get("avg_edge"))
            if avg_edge is None:
                avg_edge = self._avg([item.opportunity_score - item.risk_score for item in items])
            risk_style = self._risk_style(theme, items)
            stance = self._stance(market_status, avg_sustainability, avg_edge, risk_style, market_context)
            candidate_stocks = [self._candidate_payload(item) for item in sorted_items[:3]]
            actions.append(
                {
                    "direction": theme,
                    "risk_style": risk_style,
                    "stance": stance["label"],
                    "stance_code": stance["code"],
                    "cycle": str((leader.theme_analysis or {}).get("cycle_horizon_label") or "-"),
                    "stage": str((leader.theme_analysis or {}).get("cycle_stage_label") or "-"),
                    "score": round(avg_sustainability + avg_edge * 0.45, 1),
                    "avg_sustainability": round(avg_sustainability, 1),
                    "avg_edge": round(avg_edge, 1),
                    "reason": self._reason(market_status, leader, avg_sustainability, avg_edge, risk_style, market_context),
                    "risk": self._risk_text(market_status, leader, risk_style),
                    "leader_stock": leader.stock_name,
                    "leader_code": leader.stock_code,
                    "candidate_stocks": candidate_stocks,
                }
            )

        actions.sort(key=lambda item: (item["stance_code"] == "avoid", item["score"]), reverse=True)
        actions.sort(key=lambda item: self._stance_priority(str(item["stance_code"])), reverse=True)
        return actions

    def _capital_mode(self, market_status: MarketStatus, direction_actions: list[dict[str, Any]]) -> dict[str, Any]:
        has_defensive = any(item["risk_style"] == "defensive" for item in direction_actions)
        if market_status.mood == "strong":
            aggressive_pct, defensive_pct, cash_pct = 0.75, 0.2, 0.05
            label = "进攻轮动"
        elif market_status.mood == "neutral":
            aggressive_pct, defensive_pct, cash_pct = 0.55, 0.35, 0.1
            label = "平衡轮动"
        elif market_status.mood == "weak":
            aggressive_pct, defensive_pct, cash_pct = 0.3, 0.6 if has_defensive else 0.45, 0.1 if has_defensive else 0.25
            label = "防守轮动"
        else:
            aggressive_pct, defensive_pct, cash_pct = 0.15, 0.65 if has_defensive else 0.35, 0.2 if has_defensive else 0.5
            label = "极弱防守"

        total_target = min(1.0, aggressive_pct + defensive_pct)
        return {
            "label": label,
            "account_equity": round(self.account_equity, 2),
            "target_total_position_pct": round(total_target, 2),
            "aggressive_position_pct": round(aggressive_pct, 2),
            "defensive_position_pct": round(defensive_pct, 2),
            "cash_buffer_pct": round(cash_pct, 2),
            "explanation": (
                "对小资金账户，弱市不强制机械空仓；核心是把高波动题材仓位降下来，"
                "把剩余仓位转到低波动、防守或独立于 A 股的品种。"
            ),
        }

    def _recommended_actions(
        self,
        market_status: MarketStatus,
        direction_actions: list[dict[str, Any]],
        positions: list[Diagnosis],
        market_context: dict[str, Any] | None,
    ) -> list[str]:
        actions: list[str] = []
        if market_context and market_context.get("headline"):
            actions.append(str(market_context["headline"]))
        if market_status.mood in {"weak", "very_weak"}:
            actions.append("优先检查高波动持仓，反弹不强时从进攻仓切到防守仓，而不是继续追当天热点。")
        else:
            actions.append("优先选择持续性分数高、赔率不差、且不是日内情绪爆发的方向。")

        buildable = [item for item in direction_actions if item["stance_code"] in {"build", "hold_build"}]
        defensive = [item for item in direction_actions if item["risk_style"] == "defensive"]
        if buildable:
            top = buildable[0]
            actions.append(f"建仓方向优先看 {top['direction']}，代表为 {top['leader_stock']}，但仍按单票触发条件执行。")
        elif defensive:
            top = defensive[0]
            actions.append(f"当前更适合防守轮动，优先看 {top['direction']} 里的 {top['leader_stock']}。")
        else:
            actions.append("当前池子里没有强建仓方向，先扩充自选池或等待市场状态改善。")

        risky_positions = [
            item
            for item in positions
            if item.risk_score >= 65 or item.action in {"REDUCE", "EXIT"}
        ]
        if risky_positions:
            names = "、".join(item.stock_name for item in risky_positions[:3])
            actions.append(f"持仓里先处理风险更高的 {names}，不要为了换股而换到同样高波动的票。")
        return actions

    def _avoid_directions(self, theme_overview: list[dict[str, Any]]) -> list[dict[str, str]]:
        avoid: list[dict[str, str]] = []
        for item in sorted(theme_overview, key=lambda row: (row.get("avg_edge") or 0, row.get("avg_sustainability") or 0))[:3]:
            if (item.get("avg_edge") or 0) < 0 or (item.get("avg_sustainability") or 0) < 45:
                avoid.append(
                    {
                        "direction": str(item.get("theme") or "未识别"),
                        "reason": f"持续性 {item.get('avg_sustainability', '-')}，差值 {item.get('avg_edge', '-')}，暂不占优。",
                    }
                )
        return avoid

    def _watch_queue(self, watchlist: list[Diagnosis]) -> list[dict[str, Any]]:
        ranked = sorted(watchlist, key=self._diagnosis_rank, reverse=True)
        return [self._candidate_payload(item) for item in ranked[:5]]

    def _candidate_payload(self, item: Diagnosis) -> dict[str, Any]:
        expectation = item.expectation or {}
        plan = item.trade_plan or {}
        mainline = item.mainline_score or {}
        return {
            "stock_code": item.stock_code,
            "stock_name": item.stock_name,
            "action": item.action,
            "plan_label": str(plan.get("plan_label") or "-"),
            "edge": item.opportunity_score - item.risk_score,
            "opportunity_score": item.opportunity_score,
            "risk_score": item.risk_score,
            "payoff_grade": expectation.get("payoff_grade"),
            "expected_return_pct": expectation.get("expected_return_pct"),
            "risk_reward_ratio": expectation.get("risk_reward_ratio"),
            "holding_period": expectation.get("holding_period"),
            "mainline_score": mainline.get("score"),
            "mainline_label": mainline.get("label"),
            "mainline_level": mainline.get("level"),
        }

    def _stance(
        self,
        market_status: MarketStatus,
        avg_sustainability: float,
        avg_edge: float,
        risk_style: str,
        market_context: dict[str, Any] | None,
    ) -> dict[str, str]:
        dominant_style = str((market_context or {}).get("dominant_style") or "")
        if dominant_style and risk_style == dominant_style and avg_sustainability >= 52 and avg_edge >= -5:
            return {"code": "hold_build", "label": "顺风格跟踪"}
        if market_status.mood in {"weak", "very_weak"} and risk_style == "defensive" and avg_edge >= -10:
            return {"code": "defensive_hold", "label": "防守持仓/替代仓"}
        if avg_sustainability >= 65 and avg_edge >= 12 and market_status.mood != "very_weak":
            return {"code": "build", "label": "可建仓方向"}
        if avg_sustainability >= 55 and avg_edge >= 0:
            return {"code": "hold_build", "label": "持仓观察"}
        if risk_style != "defensive" and market_status.mood in {"weak", "very_weak"}:
            return {"code": "reduce", "label": "降低进攻仓"}
        if avg_edge < -8:
            return {"code": "avoid", "label": "暂不配置"}
        return {"code": "watch", "label": "观察等待"}

    def _reason(
        self,
        market_status: MarketStatus,
        leader: Diagnosis,
        avg_sustainability: float,
        avg_edge: float,
        risk_style: str,
        market_context: dict[str, Any] | None,
    ) -> str:
        theme = leader.theme_analysis or {}
        expectation = leader.expectation or {}
        base = (
            f"市场{market_status.mood_label}，方向持续性 {avg_sustainability:.1f}，"
            f"池内平均差值 {avg_edge:.1f}；代表股 {leader.stock_name} "
            f"处于{theme.get('cycle_stage_label', '周期不明')}。"
        )
        if expectation.get("payoff_grade"):
            base += f" 单票赔率等级 {expectation.get('payoff_grade')}。"
        if risk_style == "defensive":
            base += " 该方向更适合作为低波动或防守仓。"
        dominant_style = str((market_context or {}).get("dominant_style") or "")
        if dominant_style:
            dominant_label = str((market_context or {}).get("dominant_style_label") or dominant_style)
            relation = "顺市场上下文" if dominant_style == risk_style else "与当前主风格不完全一致"
            base += f" 市场上下文主风格为{dominant_label}，本方向{relation}。"
        return base

    def _risk_text(self, market_status: MarketStatus, leader: Diagnosis, risk_style: str) -> str:
        theme = leader.theme_analysis or {}
        expectation = leader.expectation or {}
        if risk_style == "defensive":
            return "防守方向也会低收益钝化，不能期待题材股式弹性。"
        if market_status.mood in {"weak", "very_weak"}:
            return "弱市中高波动方向容易冲高回落，适合等分歧后确认，不适合满仓追涨。"
        if theme.get("theme_temperature") == "高热":
            return "方向热度较高，次日分化风险上升。"
        if expectation.get("position_zone_label") == "20 日高位区":
            return "位置偏高，赔率会被追高风险压缩。"
        return "主要风险来自个股结构失效和市场情绪突然转弱。"

    def _risk_style(self, theme: str, items: list[Diagnosis]) -> str:
        themes = {theme}
        for item in items:
            themes.update(str(value) for value in (item.theme_analysis or {}).get("themes", []))
        if themes & DEFENSIVE_THEMES:
            return "defensive"
        if themes & CYCLICAL_THEMES:
            return "cyclical"
        if themes & GROWTH_THEMES:
            return "growth"
        return "neutral"

    def _diagnosis_rank(self, item: Diagnosis) -> float:
        expectation = item.expectation or {}
        expected_return = self._float(expectation.get("expected_return_pct")) or 0
        payoff_bonus = {"A": 12, "B": 6, "C": 0, "D": -8}.get(str(expectation.get("payoff_grade") or ""), 0)
        sustainability = self._float((item.theme_analysis or {}).get("sustainability_score")) or 0
        mainline = item.mainline_score or {}
        mainline_score = self._float(mainline.get("score")) or 0
        mainline_bonus = {
            "mainline_core": 12,
            "mainline_edge": 6,
            "rotation_candidate": 2,
            "theme_shadow": -4,
            "non_mainline": -8,
        }.get(str(mainline.get("level") or ""), 0)
        return (
            item.opportunity_score
            - item.risk_score
            + expected_return * 2
            + payoff_bonus
            + sustainability * 0.2
            + mainline_score * 0.15
            + mainline_bonus
        )

    def _stance_priority(self, stance_code: str) -> int:
        return {
            "build": 6,
            "defensive_hold": 5,
            "hold_build": 4,
            "watch": 3,
            "reduce": 2,
            "avoid": 1,
        }.get(stance_code, 0)

    def _market_posture(self, market_status: MarketStatus) -> str:
        labels = {
            "strong": "强势进攻",
            "neutral": "精选轮动",
            "weak": "弱市防守轮动",
            "very_weak": "极弱控风险",
            "unknown": "数据不足",
        }
        return labels.get(market_status.mood, market_status.mood_label)

    def _headline(self, market_status: MarketStatus, market_context: dict[str, Any] | None = None) -> str:
        if market_context and market_context.get("headline"):
            return str(market_context["headline"])
        if market_status.mood == "strong":
            return "可以寻找顺市场方向的持续性主线，但仍要避免日内追高。"
        if market_status.mood == "neutral":
            return "适合从持仓和自选池里做强弱切换，优先看赔率和周期。"
        if market_status.mood == "weak":
            return "弱市不是完全不能持仓，但高波动进攻仓要让位给防守或低相关资产。"
        if market_status.mood == "very_weak":
            return "极弱环境先保护本金，除非是低波动防守仓，否则不主动扩大风险暴露。"
        return "市场数据不足，先降低交易频率。"

    def _compact_market_context(self, market_context: dict[str, Any] | None) -> dict[str, Any] | None:
        if not market_context:
            return None
        return {
            "headline": market_context.get("headline"),
            "dominant_style": market_context.get("dominant_style"),
            "dominant_style_label": market_context.get("dominant_style_label"),
            "style_scores": market_context.get("style_scores"),
            "leading_boards": market_context.get("leading_boards"),
            "lagging_boards": market_context.get("lagging_boards"),
            "reliability": market_context.get("reliability"),
            "update_time": market_context.get("update_time"),
        }

    def _avg(self, values: list[float | None]) -> float:
        valid = [value for value in values if value is not None]
        return sum(valid) / len(valid) if valid else 0.0

    def _float(self, value: object) -> float | None:
        try:
            if value in (None, "", "-"):
                return None
            return float(value)
        except (TypeError, ValueError):
            return None

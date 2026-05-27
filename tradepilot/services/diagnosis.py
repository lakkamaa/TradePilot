from __future__ import annotations

from datetime import datetime

from tradepilot.core.config import Settings
from tradepilot.database import Database
from tradepilot.models import Diagnosis, Position
from tradepilot.providers.akshare_provider import AkshareProvider
from tradepilot.services.llm import LlmClient
from tradepilot.services.scoring import StockScorer


class DiagnosisService:
    def __init__(
        self,
        db: Database,
        provider: AkshareProvider,
        scorer: StockScorer,
        settings: Settings,
        llm_client: LlmClient,
    ) -> None:
        self.db = db
        self.provider = provider
        self.scorer = scorer
        self.settings = settings
        self.llm_client = llm_client

    async def diagnose(self, stock_code: str, include_ai: bool = False) -> Diagnosis:
        position = self._position_or_none(stock_code)
        stock_name = position.stock_name if position else self.db.find_stock_name(stock_code) or stock_code
        snapshot = self.provider.get_snapshot(stock_code, stock_name)
        score = self.scorer.score(snapshot.quote, snapshot.history, position)
        quote_name = snapshot.quote.stock_name or stock_name
        trade_plan = self._trade_plan(snapshot.quote.current_price, score, position)
        explanation = self._explanation(score)

        diagnosis = Diagnosis(
            stock_code=stock_code,
            stock_name=quote_name,
            diagnosis_time=datetime.now(),
            quote=snapshot.quote,
            opportunity_score=score.opportunity_score,
            risk_score=score.risk_score,
            rating=score.rating,
            action=score.action,
            reasons=score.reasons,
            risk_flags=score.risk_flags,
            explanation=explanation,
            trade_plan=trade_plan,
            strategy_version=self.settings.strategy_version,
            score_config_version=self.settings.score_config_version,
        )

        if include_ai:
            try:
                diagnosis.ai_commentary = await self.llm_client.explain_diagnosis(diagnosis)
            except Exception as exc:
                diagnosis.ai_commentary = f"AI 解释暂不可用：{type(exc).__name__}"

        self.db.save_diagnosis(diagnosis)
        return diagnosis

    async def analyze_all(self, include_ai: bool = False) -> dict[str, list[Diagnosis]]:
        positions = self.db.list_positions()
        watchlist = self.db.list_watchlist()
        position_codes = {item.stock_code for item in positions}

        position_diagnoses = [await self.diagnose(item.stock_code, include_ai=include_ai) for item in positions]
        watchlist_diagnoses = [
            await self.diagnose(item.stock_code, include_ai=False)
            for item in watchlist
            if item.stock_code not in position_codes
        ]
        watchlist_diagnoses.sort(key=lambda item: (item.opportunity_score - item.risk_score), reverse=True)
        return {"positions": position_diagnoses, "watchlist": watchlist_diagnoses}

    async def compare(self, candidate_code: str, include_ai: bool = False) -> dict[str, object]:
        candidate = await self.diagnose(candidate_code, include_ai=include_ai)
        holdings = [await self.diagnose(item.stock_code, include_ai=False) for item in self.db.list_positions()]
        holdings.sort(key=lambda item: (item.opportunity_score - item.risk_score))

        weakest = holdings[0] if holdings else None
        candidate_edge = candidate.opportunity_score - candidate.risk_score
        weakest_edge = (weakest.opportunity_score - weakest.risk_score) if weakest else 0
        edge_gap = candidate_edge - weakest_edge

        if candidate.risk_score >= 70:
            decision = "不建议换入，候选股风险偏高"
        elif edge_gap >= 18:
            decision = "可作为换股候选，但仍需按预案和仓位约束执行"
        elif edge_gap >= 8:
            decision = "优势不够明显，适合观察或小仓试错"
        else:
            decision = "不建议为了换股而换股"

        return {
            "candidate": candidate,
            "holdings": holdings,
            "weakest_holding": weakest,
            "edge_gap": edge_gap,
            "decision": decision,
        }

    def _position_or_none(self, stock_code: str) -> Position | None:
        for item in self.db.list_positions():
            if item.stock_code == stock_code:
                return item
        return None

    def _trade_plan(self, current_price: float | None, score, position: Position | None) -> dict[str, object]:
        plan_type = "hold" if position else "watch"
        if score.action in {"REDUCE", "EXIT"}:
            plan_type = "reduce"
        elif score.action in {"SWITCH_CANDIDATE", "ADD"}:
            plan_type = "candidate"

        max_position_pct = 1.0 if score.risk_score <= 55 and score.opportunity_score >= 75 else 0.3
        if score.risk_score >= 70:
            max_position_pct = 0.0 if not position else 0.2

        return {
            "plan_type": plan_type,
            "current_price": current_price,
            "stop_loss_price": score.stop_loss_price,
            "take_profit_prices": score.take_profit_prices,
            "max_position_pct": max_position_pct,
            "invalid_condition": "跌破止损价、关键均线失守或市场情绪明显转弱",
            "add_position_condition": score.add_position_condition,
            "reduce_position_condition": score.reduce_position_condition,
            "no_trade_condition": score.no_trade_condition,
            "full_position_requires_second_confirm": True,
        }

    def _explanation(self, score) -> str:
        risk_text = "、".join(score.risk_flags) if score.risk_flags else "暂无明显硬风险"
        return (
            f"评级为{score.rating}，建议动作为 {score.action}。"
            f"机会分 {score.opportunity_score}，风险分 {score.risk_score}。"
            f"主要风险：{risk_text}。"
        )


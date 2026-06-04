from __future__ import annotations

import asyncio
from datetime import datetime

from tradepilot.core.config import Settings
from tradepilot.database import Database
from tradepilot.models import Diagnosis, MarketStatus, Position
from tradepilot.providers.akshare_provider import AkshareProvider
from tradepilot.services.direction_plan import DirectionPlanner
from tradepilot.services.expectation import ExpectationBuilder
from tradepilot.services.llm import LlmClient
from tradepilot.services.mainline_score import MainlineCoreScorer
from tradepilot.services.market import MarketService
from tradepilot.services.market_context import MarketContextService
from tradepilot.services.profile_scores import ProfileScoreBuilder
from tradepilot.services.scoring import StockScorer
from tradepilot.services.theme_cycle import ThemeCycleAnalyzer
from tradepilot.services.trade_plan import TradePlanBuilder


class DiagnosisService:
    def __init__(
        self,
        db: Database,
        provider: AkshareProvider,
        scorer: StockScorer,
        settings: Settings,
        llm_client: LlmClient,
        market_service: MarketService,
        market_context_service: MarketContextService,
    ) -> None:
        self.db = db
        self.provider = provider
        self.scorer = scorer
        self.settings = settings
        self.llm_client = llm_client
        self.market_service = market_service
        self.market_context_service = market_context_service
        self.trade_plan_builder = TradePlanBuilder(settings.account_equity, settings.refresh_times)
        self.theme_cycle_analyzer = ThemeCycleAnalyzer()
        self.expectation_builder = ExpectationBuilder(settings.account_equity)
        self.profile_score_builder = ProfileScoreBuilder()
        self.mainline_core_scorer = MainlineCoreScorer()
        self.direction_planner = DirectionPlanner(settings.account_equity)

    async def diagnose(self, stock_code: str, include_ai: bool = False) -> Diagnosis:
        diagnosis = await self._build_diagnosis(stock_code, include_ai=include_ai)
        self.db.save_diagnosis(diagnosis)
        return diagnosis

    def _build_diagnosis_sync(
        self,
        stock_code: str,
        market_context: dict[str, object] | None = None,
    ) -> Diagnosis:
        position = self._position_or_none(stock_code)
        stock_name = position.stock_name if position else self.db.find_stock_name(stock_code) or stock_code
        snapshot = self.provider.get_snapshot(stock_code, stock_name)
        score = self.scorer.score(snapshot.quote, snapshot.history, position)
        market_status = self.market_service.get_market_status()
        quote_name = snapshot.quote.stock_name or stock_name
        stock_context = self.market_context_service.get_stock_context(stock_code, quote_name)
        active_market_context = market_context or self.market_context_service.get_cached_base_context()
        compact_market_context = self._compact_market_context(active_market_context)
        trade_plan = self.trade_plan_builder.build(snapshot.quote, score, position, market_status)
        theme_analysis = self.theme_cycle_analyzer.analyze(
            stock_code=stock_code,
            stock_name=quote_name,
            quote=snapshot.quote,
            history=snapshot.history,
            market_status=market_status,
            stock_context=stock_context,
            market_context=active_market_context,
        )
        expectation = self.expectation_builder.build(
            quote=snapshot.quote,
            history=snapshot.history,
            score=score,
            position=position,
            market_status=market_status,
            trade_plan=trade_plan,
            theme_analysis=theme_analysis,
        )
        profile_scores = self.profile_score_builder.build(
            quote=snapshot.quote,
            history=snapshot.history,
            score=score,
            position=position,
            market_status=market_status,
            theme_analysis=theme_analysis,
            expectation=expectation,
            stock_context=stock_context,
            market_context=active_market_context,
        )
        mainline_score = self.mainline_core_scorer.build(
            quote=snapshot.quote,
            history=snapshot.history,
            score=score,
            market_status=market_status,
            theme_analysis=theme_analysis,
            stock_context=stock_context,
            market_context=active_market_context,
            profile_scores=profile_scores,
        )
        explanation = self._explanation(score, market_status)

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
            theme_analysis=theme_analysis,
            stock_context=stock_context,
            market_context=compact_market_context,
            expectation=expectation,
            profile_scores=profile_scores,
            mainline_score=mainline_score,
            strategy_version=self.settings.strategy_version,
            score_config_version=self.settings.score_config_version,
            market_status=market_status,
        )

        return diagnosis

    async def _build_diagnosis(self, stock_code: str, include_ai: bool = False) -> Diagnosis:
        diagnosis = await asyncio.to_thread(self._build_diagnosis_sync, stock_code)
        if include_ai:
            try:
                diagnosis.ai_commentary = await self.llm_client.explain_diagnosis(diagnosis)
            except Exception as exc:
                diagnosis.ai_commentary = f"AI 解释暂不可用：{type(exc).__name__}"
        return diagnosis

    async def analyze_all(self, include_ai: bool = False) -> dict[str, object]:
        stock_universe = self._stock_universe()
        market_context = self.market_context_service.get_market_context(stock_universe=stock_universe)
        position_diagnoses, watchlist_diagnoses = await self._diagnose_universe(
            include_ai=include_ai,
            market_context=market_context,
        )
        watchlist_diagnoses.sort(key=lambda item: (item.opportunity_score - item.risk_score), reverse=True)
        all_diagnoses = position_diagnoses + watchlist_diagnoses
        market_status = self.market_service.get_market_status()
        theme_overview = self.theme_cycle_analyzer.build_overview(all_diagnoses)
        return {
            "market": market_status,
            "market_context": market_context,
            "theme_overview": theme_overview,
            "direction_plan": self.direction_planner.build(
                market_status=market_status,
                positions=position_diagnoses,
                watchlist=watchlist_diagnoses,
                theme_overview=theme_overview,
                market_context=market_context,
            ),
            "positions": position_diagnoses,
            "watchlist": watchlist_diagnoses,
        }

    async def direction_plan(self, include_ai: bool = False) -> dict[str, object]:
        stock_universe = self._stock_universe()
        market_context = self.market_context_service.get_market_context(stock_universe=stock_universe)
        position_diagnoses, watchlist_diagnoses = await self._diagnose_universe(
            include_ai=include_ai,
            market_context=market_context,
        )
        watchlist_diagnoses.sort(key=lambda item: (item.opportunity_score - item.risk_score), reverse=True)
        all_diagnoses = position_diagnoses + watchlist_diagnoses
        market_status = self.market_service.get_market_status()
        theme_overview = self.theme_cycle_analyzer.build_overview(all_diagnoses)
        return self.direction_planner.build(
            market_status=market_status,
            positions=position_diagnoses,
            watchlist=watchlist_diagnoses,
            theme_overview=theme_overview,
            market_context=market_context,
        )

    async def compare(self, candidate_code: str, include_ai: bool = False) -> dict[str, object]:
        candidate = await self.diagnose(candidate_code, include_ai=include_ai)
        holdings = [await self.diagnose(item.stock_code, include_ai=False) for item in self.db.list_positions()]
        holdings.sort(key=lambda item: (item.opportunity_score - item.risk_score))

        weakest = holdings[0] if holdings else None
        candidate_edge = candidate.opportunity_score - candidate.risk_score
        weakest_edge = (weakest.opportunity_score - weakest.risk_score) if weakest else 0
        edge_gap = candidate_edge - weakest_edge

        market_status = self.market_service.get_market_status()
        candidate_plan_type = str(candidate.trade_plan.get("plan_type", "watch"))
        candidate_max_position = float(candidate.trade_plan.get("max_position_pct") or 0)
        if market_status.mood == "very_weak" and candidate_max_position <= 0:
            decision = "市场极弱，候选股暂不满足换入预案，先观察不主动换仓"
        elif market_status.mood in {"weak", "very_weak"} and candidate.risk_score >= 55:
            decision = "市场偏弱且候选股风险不低，不建议主动换入"
        elif candidate.risk_score >= 70:
            decision = "不建议换入，候选股风险偏高"
        elif edge_gap >= 18 and candidate_plan_type == "candidate" and candidate_max_position > 0:
            decision = "可作为换股候选，但仍需按预案和仓位约束执行"
        elif edge_gap >= 18:
            decision = "候选股相对更强，但当前预案不支持立即换入，等待触发条件"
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
            "market": market_status,
        }

    def _position_or_none(self, stock_code: str) -> Position | None:
        for item in self.db.list_positions():
            if item.stock_code == stock_code:
                return item
        return None

    async def _diagnose_universe(
        self,
        include_ai: bool = False,
        market_context: dict[str, object] | None = None,
    ) -> tuple[list[Diagnosis], list[Diagnosis]]:
        positions = self.db.list_positions()
        watchlist = self.db.list_watchlist()
        position_codes = {item.stock_code for item in positions}

        semaphore = asyncio.Semaphore(4)

        async def build(stock_code: str, use_ai: bool) -> Diagnosis:
            async with semaphore:
                diagnosis = await asyncio.to_thread(self._build_diagnosis_sync, stock_code, market_context)
                if use_ai:
                    try:
                        diagnosis.ai_commentary = await self.llm_client.explain_diagnosis(diagnosis)
                    except Exception as exc:
                        diagnosis.ai_commentary = f"AI 解释暂不可用：{type(exc).__name__}"
                return diagnosis

        position_diagnoses = list(
            await asyncio.gather(*(build(item.stock_code, include_ai) for item in positions))
        )
        watchlist_diagnoses = list(
            await asyncio.gather(
                *(
                    build(item.stock_code, False)
                    for item in watchlist
                    if item.stock_code not in position_codes
                )
            )
        )
        for diagnosis in position_diagnoses + watchlist_diagnoses:
            self.db.save_diagnosis(diagnosis)
        return position_diagnoses, watchlist_diagnoses

    def _stock_universe(self) -> dict[str, str]:
        universe: dict[str, str] = {}
        for item in self.db.list_positions():
            universe[item.stock_code] = item.stock_name
        for item in self.db.list_watchlist():
            universe.setdefault(item.stock_code, item.stock_name)
        return universe

    def _compact_market_context(self, market_context: dict[str, object] | None) -> dict[str, object] | None:
        if not market_context:
            return None
        return {
            "headline": market_context.get("headline"),
            "dominant_style": market_context.get("dominant_style"),
            "dominant_style_label": market_context.get("dominant_style_label"),
            "style_scores": market_context.get("style_scores"),
            "reliability": market_context.get("reliability"),
            "update_time": market_context.get("update_time"),
        }

    def resolve_stock_name(self, stock_code: str) -> str:
        known_name = self.db.find_stock_name(stock_code)
        if known_name:
            return known_name

        snapshot = self.provider.get_snapshot(stock_code, stock_code)
        return snapshot.quote.stock_name or stock_code

    def _explanation(self, score, market_status: MarketStatus) -> str:
        risk_text = "、".join(score.risk_flags) if score.risk_flags else "暂无明显硬风险"
        return (
            f"评级为{score.rating}，建议动作为 {score.action}。"
            f"机会分 {score.opportunity_score}，风险分 {score.risk_score}。"
            f"市场状态：{market_status.mood_label}。主要风险：{risk_text}。"
        )

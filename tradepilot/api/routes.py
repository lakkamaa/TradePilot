from __future__ import annotations

from fastapi import APIRouter, HTTPException

from tradepilot.core.config import Settings
from tradepilot.database import Database
from tradepilot.models import (
    AnalyzeRequest,
    CompareRequest,
    DiagnoseRequest,
    DirectionPlanRequest,
    MarketContextRequest,
    PositionIn,
    TradeRecordIn,
    WatchlistItemIn,
)
from tradepilot.services.diagnosis import DiagnosisService
from tradepilot.services.market import MarketService
from tradepilot.services.market_context import MarketContextService


def create_router(
    db: Database,
    settings: Settings,
    diagnosis_service: DiagnosisService,
    market_service: MarketService,
    market_context_service: MarketContextService,
) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    def health() -> dict[str, object]:
        return {"status": "ok", "app": settings.app_name}

    @router.get("/settings/status")
    def settings_status() -> dict[str, object]:
        return {
            "has_tushare": settings.has_tushare,
            "has_llm": settings.has_llm,
            "llm_model": "configured" if settings.has_llm else None,
            "refresh_times": settings.refresh_times,
            "strategy_version": settings.strategy_version,
            "score_config_version": settings.score_config_version,
        }

    @router.get("/positions")
    def list_positions():
        return db.list_positions()

    @router.post("/positions")
    def upsert_position(item: PositionIn):
        try:
            stock_name = item.stock_name or diagnosis_service.resolve_stock_name(item.stock_code)
            return db.upsert_position(item.model_copy(update={"stock_name": stock_name}))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.get("/trades")
    def list_trades(limit: int = 30):
        return db.list_trade_records(limit=max(1, min(limit, 200)))

    @router.post("/trades")
    async def record_trade(item: TradeRecordIn):
        try:
            stock_name = item.stock_name or diagnosis_service.resolve_stock_name(item.stock_code)
            decision_snapshot = None
            try:
                diagnosis = await diagnosis_service.diagnose(item.stock_code, include_ai=False)
                decision_snapshot = _trade_decision_snapshot(diagnosis)
            except Exception as exc:
                decision_snapshot = {
                    "status": "diagnosis_unavailable",
                    "error": type(exc).__name__,
                }
            return db.record_trade(item, stock_name, decision_snapshot=decision_snapshot)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.get("/watchlist")
    def list_watchlist():
        return db.list_watchlist()

    @router.get("/market/status")
    def market_status(force_refresh: bool = False):
        return market_service.get_market_status(force_refresh=force_refresh)

    @router.post("/market/context")
    def market_context(request: MarketContextRequest):
        stock_universe: dict[str, str] = {}
        for item in db.list_positions():
            stock_universe[item.stock_code] = item.stock_name
        for item in db.list_watchlist():
            stock_universe.setdefault(item.stock_code, item.stock_name)
        try:
            return market_context_service.get_market_context(
                force_refresh=request.force_refresh,
                stock_universe=stock_universe,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.post("/watchlist")
    def upsert_watchlist_item(item: WatchlistItemIn):
        try:
            stock_name = item.stock_name or diagnosis_service.resolve_stock_name(item.stock_code)
            return db.upsert_watchlist_item(item.model_copy(update={"stock_name": stock_name}))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.delete("/watchlist/{stock_code}")
    def delete_watchlist_item(stock_code: str):
        try:
            return db.deactivate_watchlist_item(stock_code)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/diagnose")
    async def diagnose(request: DiagnoseRequest):
        try:
            return await diagnosis_service.diagnose(request.stock_code, include_ai=request.include_ai)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.post("/analyze")
    async def analyze(request: AnalyzeRequest):
        try:
            return await diagnosis_service.analyze_all(include_ai=request.include_ai)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.post("/direction-plan")
    async def direction_plan(request: DirectionPlanRequest):
        try:
            return await diagnosis_service.direction_plan(include_ai=request.include_ai)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @router.post("/compare")
    async def compare(request: CompareRequest):
        try:
            return await diagnosis_service.compare(request.candidate_code, include_ai=request.include_ai)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    return router


def _trade_decision_snapshot(diagnosis) -> dict[str, object]:
    mainline = diagnosis.mainline_score or {}
    profile = diagnosis.profile_scores or {}
    intraday = profile.get("intraday") or {}
    theme = diagnosis.theme_analysis or {}
    plan = diagnosis.trade_plan or {}
    market = diagnosis.market_status
    return {
        "status": "ok",
        "captured_at": diagnosis.diagnosis_time.isoformat(),
        "stock_code": diagnosis.stock_code,
        "stock_name": diagnosis.stock_name,
        "action": diagnosis.action,
        "rating": diagnosis.rating,
        "opportunity_score": diagnosis.opportunity_score,
        "risk_score": diagnosis.risk_score,
        "mainline": {
            "score": mainline.get("score"),
            "label": mainline.get("label"),
            "level": mainline.get("level"),
            "summary": mainline.get("summary"),
            "decision_notes": mainline.get("decision_notes"),
            "risk_notes": mainline.get("risk_notes"),
        },
        "profile": {
            "label": profile.get("profile_label"),
            "type": profile.get("profile_type"),
            "intraday_state": intraday.get("state"),
            "watch_price": intraday.get("watch_price"),
            "risk_price": intraday.get("risk_price"),
            "breakout_price": intraday.get("breakout_price"),
        },
        "theme": {
            "primary_theme": theme.get("primary_theme"),
            "cycle_stage_label": theme.get("cycle_stage_label"),
            "sustainability_score": theme.get("sustainability_score"),
            "direction_relation_label": theme.get("direction_relation_label"),
        },
        "trade_plan": {
            "plan_label": plan.get("plan_label"),
            "primary_action": plan.get("primary_action"),
            "stop_loss_price": plan.get("stop_loss_price"),
            "take_profit_prices": plan.get("take_profit_prices"),
            "max_position_pct": plan.get("max_position_pct"),
        },
        "market": {
            "mood": market.mood if market else None,
            "mood_label": market.mood_label if market else None,
            "score": market.score if market else None,
        },
    }

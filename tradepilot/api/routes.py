from __future__ import annotations

from fastapi import APIRouter, HTTPException

from tradepilot.core.config import Settings
from tradepilot.database import Database
from tradepilot.models import AnalyzeRequest, CompareRequest, DiagnoseRequest, PositionIn, WatchlistItemIn
from tradepilot.services.diagnosis import DiagnosisService
from tradepilot.services.market import MarketService


def create_router(
    db: Database,
    settings: Settings,
    diagnosis_service: DiagnosisService,
    market_service: MarketService,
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
        return db.upsert_position(item)

    @router.get("/watchlist")
    def list_watchlist():
        return db.list_watchlist()

    @router.get("/market/status")
    def market_status(force_refresh: bool = False):
        return market_service.get_market_status(force_refresh=force_refresh)

    @router.post("/watchlist")
    def upsert_watchlist_item(item: WatchlistItemIn):
        return db.upsert_watchlist_item(item)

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

    @router.post("/compare")
    async def compare(request: CompareRequest):
        try:
            return await diagnosis_service.compare(request.candidate_code, include_ai=request.include_ai)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    return router

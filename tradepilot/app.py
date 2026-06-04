from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tradepilot.api.routes import create_router
from tradepilot.core.config import get_settings
from tradepilot.database import Database
from tradepilot.providers.akshare_provider import AkshareProvider
from tradepilot.providers.composite_provider import CompositeMarketProvider
from tradepilot.providers.eastmoney_provider import EastmoneyProvider
from tradepilot.providers.sina_provider import SinaProvider
from tradepilot.providers.tencent_provider import TencentProvider
from tradepilot.providers.tushare_provider import TushareProvider
from tradepilot.providers.yahoo_provider import YahooProvider
from tradepilot.services.diagnosis import DiagnosisService
from tradepilot.services.llm import LlmClient
from tradepilot.services.market import MarketService
from tradepilot.services.market_context import MarketContextService
from tradepilot.services.scoring import StockScorer


def create_app() -> FastAPI:
    settings = get_settings()
    db = Database(settings.database_path)
    db.init_schema()
    db.seed_initial_data()

    provider = CompositeMarketProvider(
        EastmoneyProvider(),
        TencentProvider(),
        SinaProvider(),
        YahooProvider(),
        AkshareProvider(),
        TushareProvider(settings),
    )
    scorer = StockScorer()
    llm_client = LlmClient(settings)
    market_service = MarketService()
    market_context_service = MarketContextService()
    diagnosis_service = DiagnosisService(
        db,
        provider,
        scorer,
        settings,
        llm_client,
        market_service,
        market_context_service,
    )

    app = FastAPI(title=settings.app_name)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(create_router(db, settings, diagnosis_service, market_service, market_context_service))
    return app


app = create_app()

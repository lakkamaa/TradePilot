from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


Action = Literal["HOLD", "REDUCE", "ADD", "EXIT", "WATCH", "SWITCH_CANDIDATE", "NO_ACTION"]
SourceType = Literal["holding", "self_selected", "friend_recommended", "temporary", "system"]
MarketMood = Literal["strong", "neutral", "weak", "very_weak", "unknown"]
TradeSide = Literal["BUY", "SELL"]


class PositionIn(BaseModel):
    stock_code: str = Field(min_length=6, max_length=6)
    stock_name: str | None = None
    cost_price: float = Field(gt=0)
    quantity: int = Field(gt=0)
    original_reason: str | None = None


class Position(PositionIn):
    id: str
    stock_name: str
    quantity: int = Field(ge=0)
    active: bool = True
    opened_at: datetime | None = None
    market_value: float | None = None
    profit_pct: float | None = None


class WatchlistItemIn(BaseModel):
    stock_code: str = Field(min_length=6, max_length=6)
    stock_name: str | None = None
    source_type: SourceType = "self_selected"
    source_note: str | None = None
    tags: list[str] = Field(default_factory=list)


class WatchlistItem(WatchlistItemIn):
    id: str
    stock_name: str
    active: bool = True
    added_at: datetime | None = None


class TradeRecordIn(BaseModel):
    stock_code: str = Field(min_length=6, max_length=6)
    side: TradeSide
    price: float = Field(gt=0)
    quantity: int = Field(gt=0)
    stock_name: str | None = None
    trade_time: datetime | None = None
    execution_type: str = "active"
    notes: str | None = None

    @field_validator("quantity")
    @classmethod
    def quantity_must_be_lot(cls, value: int) -> int:
        if value % 100 != 0:
            raise ValueError("A 股买卖数量必须是 100 股的整数倍")
        return value


class TradeRecord(TradeRecordIn):
    id: str
    stock_name: str
    amount: float
    realized_pnl: float | None = None
    position_after_quantity: int
    position_after_cost_price: float | None = None
    decision_snapshot: dict[str, Any] | None = None
    created_at: datetime | None = None


class TradeRecordResult(BaseModel):
    record: TradeRecord
    position: Position | None = None


class MarketQuote(BaseModel):
    stock_code: str
    stock_name: str
    current_price: float | None = None
    change: float | None = None
    pct_change: float | None = None
    open_price: float | None = None
    high_price: float | None = None
    low_price: float | None = None
    previous_close: float | None = None
    volume: float | None = None
    amount: float | None = None
    turnover_rate: float | None = None
    update_time: datetime
    source: str
    status: str = "ok"


class IndexQuote(BaseModel):
    code: str
    name: str
    current_price: float | None = None
    change: float | None = None
    pct_change: float | None = None
    update_time: datetime
    source: str
    status: str = "ok"


class MarketBreadth(BaseModel):
    rising_count: int = 0
    falling_count: int = 0
    flat_count: int = 0
    total_count: int = 0
    rising_ratio: float | None = None
    falling_ratio: float | None = None
    source: str
    status: str = "ok"


class MarketStatus(BaseModel):
    score: int
    mood: MarketMood
    mood_label: str
    summary: str
    recommended_total_position_pct: float
    recommended_single_position_pct: float
    indices: list[IndexQuote]
    breadth: MarketBreadth | None = None
    risk_flags: list[str] = Field(default_factory=list)
    update_time: datetime
    source: str


class ScoreBreakdown(BaseModel):
    opportunity_score: int
    risk_score: int
    rating: str
    action: Action
    reasons: list[str]
    risk_flags: list[str]
    stop_loss_price: float | None = None
    take_profit_prices: list[float] = Field(default_factory=list)
    no_trade_condition: str | None = None
    add_position_condition: str | None = None
    reduce_position_condition: str | None = None


class Diagnosis(BaseModel):
    stock_code: str
    stock_name: str
    diagnosis_time: datetime
    quote: MarketQuote | None = None
    opportunity_score: int
    risk_score: int
    rating: str
    action: Action
    reasons: list[str]
    risk_flags: list[str]
    explanation: str
    trade_plan: dict[str, Any]
    theme_analysis: dict[str, Any] | None = None
    stock_context: dict[str, Any] | None = None
    market_context: dict[str, Any] | None = None
    expectation: dict[str, Any] | None = None
    profile_scores: dict[str, Any] | None = None
    mainline_score: dict[str, Any] | None = None
    strategy_version: str
    score_config_version: str
    market_status: MarketStatus | None = None
    ai_commentary: str | None = None


class DiagnoseRequest(BaseModel):
    stock_code: str = Field(min_length=6, max_length=6)
    include_ai: bool = False


class AnalyzeRequest(BaseModel):
    include_ai: bool = False


class CompareRequest(BaseModel):
    candidate_code: str = Field(min_length=6, max_length=6)
    include_ai: bool = False


class DirectionPlanRequest(BaseModel):
    include_ai: bool = False


class MarketContextRequest(BaseModel):
    force_refresh: bool = False

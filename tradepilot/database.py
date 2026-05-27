from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import duckdb

from tradepilot.core.seed_data import INITIAL_POSITIONS, INITIAL_WATCHLIST
from tradepilot.models import Diagnosis, Position, PositionIn, WatchlistItem, WatchlistItemIn


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.path))

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                create table if not exists positions (
                    id varchar primary key,
                    stock_code varchar unique not null,
                    stock_name varchar not null,
                    cost_price double not null,
                    quantity integer not null,
                    original_reason varchar,
                    active boolean not null default true,
                    opened_at timestamp not null default current_timestamp,
                    created_at timestamp not null default current_timestamp,
                    updated_at timestamp not null default current_timestamp
                )
                """
            )
            conn.execute(
                """
                create table if not exists watchlist_items (
                    id varchar primary key,
                    stock_code varchar unique not null,
                    stock_name varchar not null,
                    source_type varchar not null,
                    source_note varchar,
                    tags_json varchar not null default '[]',
                    active boolean not null default true,
                    added_at timestamp not null default current_timestamp,
                    created_at timestamp not null default current_timestamp,
                    updated_at timestamp not null default current_timestamp
                )
                """
            )
            conn.execute(
                """
                create table if not exists diagnosis_records (
                    id varchar primary key,
                    stock_code varchar not null,
                    stock_name varchar not null,
                    diagnosis_time timestamp not null,
                    opportunity_score integer not null,
                    risk_score integer not null,
                    rating varchar not null,
                    action varchar not null,
                    explanation varchar not null,
                    reasons_json varchar not null,
                    risk_flags_json varchar not null,
                    quote_json varchar,
                    trade_plan_json varchar not null,
                    ai_commentary varchar,
                    strategy_version varchar not null,
                    score_config_version varchar not null
                )
                """
            )

    def seed_initial_data(self) -> None:
        with self.connect() as conn:
            position_count = conn.execute("select count(*) from positions").fetchone()[0]
            watchlist_count = conn.execute("select count(*) from watchlist_items").fetchone()[0]

        if position_count == 0:
            for item in INITIAL_POSITIONS:
                self.upsert_position(PositionIn(**item))

        if watchlist_count == 0:
            for item in INITIAL_WATCHLIST:
                self.upsert_watchlist_item(WatchlistItemIn(**item))

    def upsert_position(self, item: PositionIn) -> Position:
        record_id = str(uuid.uuid4())
        with self.connect() as conn:
            existing = conn.execute(
                "select id from positions where stock_code = ?",
                [item.stock_code],
            ).fetchone()
            if existing:
                record_id = existing[0]
                conn.execute(
                    """
                    update positions
                    set stock_name = ?, cost_price = ?, quantity = ?, original_reason = ?,
                        active = true, updated_at = current_timestamp
                    where stock_code = ?
                    """,
                    [item.stock_name, item.cost_price, item.quantity, item.original_reason, item.stock_code],
                )
            else:
                conn.execute(
                    """
                    insert into positions (id, stock_code, stock_name, cost_price, quantity, original_reason)
                    values (?, ?, ?, ?, ?, ?)
                    """,
                    [record_id, item.stock_code, item.stock_name, item.cost_price, item.quantity, item.original_reason],
                )
        return self.get_position(item.stock_code)

    def get_position(self, stock_code: str) -> Position:
        rows = self._fetch_dicts(
            """
            select id, stock_code, stock_name, cost_price, quantity, original_reason, active, opened_at
            from positions where stock_code = ?
            """,
            [stock_code],
        )
        if not rows:
            raise KeyError(f"Position not found: {stock_code}")
        return Position(**rows[0])

    def list_positions(self) -> list[Position]:
        rows = self._fetch_dicts(
            """
            select id, stock_code, stock_name, cost_price, quantity, original_reason, active, opened_at
            from positions
            where active = true
            order by opened_at asc
            """
        )
        return [Position(**row) for row in rows]

    def upsert_watchlist_item(self, item: WatchlistItemIn) -> WatchlistItem:
        record_id = str(uuid.uuid4())
        tags_json = json.dumps(item.tags, ensure_ascii=False)
        with self.connect() as conn:
            existing = conn.execute(
                "select id from watchlist_items where stock_code = ?",
                [item.stock_code],
            ).fetchone()
            if existing:
                record_id = existing[0]
                conn.execute(
                    """
                    update watchlist_items
                    set stock_name = ?, source_type = ?, source_note = ?, tags_json = ?,
                        active = true, updated_at = current_timestamp
                    where stock_code = ?
                    """,
                    [item.stock_name, item.source_type, item.source_note, tags_json, item.stock_code],
                )
            else:
                conn.execute(
                    """
                    insert into watchlist_items (id, stock_code, stock_name, source_type, source_note, tags_json)
                    values (?, ?, ?, ?, ?, ?)
                    """,
                    [record_id, item.stock_code, item.stock_name, item.source_type, item.source_note, tags_json],
                )
        return self.get_watchlist_item(item.stock_code)

    def get_watchlist_item(self, stock_code: str) -> WatchlistItem:
        rows = self._fetch_dicts(
            """
            select id, stock_code, stock_name, source_type, source_note, tags_json, active, added_at
            from watchlist_items where stock_code = ?
            """,
            [stock_code],
        )
        if not rows:
            raise KeyError(f"Watchlist item not found: {stock_code}")
        return self._watchlist_from_row(rows[0])

    def list_watchlist(self) -> list[WatchlistItem]:
        rows = self._fetch_dicts(
            """
            select id, stock_code, stock_name, source_type, source_note, tags_json, active, added_at
            from watchlist_items
            where active = true
            order by added_at asc
            """
        )
        return [self._watchlist_from_row(row) for row in rows]

    def save_diagnosis(self, diagnosis: Diagnosis) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                insert into diagnosis_records (
                    id, stock_code, stock_name, diagnosis_time, opportunity_score, risk_score,
                    rating, action, explanation, reasons_json, risk_flags_json, quote_json,
                    trade_plan_json, ai_commentary, strategy_version, score_config_version
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    str(uuid.uuid4()),
                    diagnosis.stock_code,
                    diagnosis.stock_name,
                    diagnosis.diagnosis_time,
                    diagnosis.opportunity_score,
                    diagnosis.risk_score,
                    diagnosis.rating,
                    diagnosis.action,
                    diagnosis.explanation,
                    json.dumps(diagnosis.reasons, ensure_ascii=False),
                    json.dumps(diagnosis.risk_flags, ensure_ascii=False),
                    diagnosis.quote.model_dump_json() if diagnosis.quote else None,
                    json.dumps(diagnosis.trade_plan, ensure_ascii=False),
                    diagnosis.ai_commentary,
                    diagnosis.strategy_version,
                    diagnosis.score_config_version,
                ],
            )

    def find_stock_name(self, stock_code: str) -> str | None:
        row = None
        with self.connect() as conn:
            row = conn.execute(
                """
                select stock_name from positions where stock_code = ?
                union all
                select stock_name from watchlist_items where stock_code = ?
                limit 1
                """,
                [stock_code, stock_code],
            ).fetchone()
        return row[0] if row else None

    def _watchlist_from_row(self, row: dict[str, Any]) -> WatchlistItem:
        tags = json.loads(row.pop("tags_json") or "[]")
        return WatchlistItem(**row, tags=tags)

    def _fetch_dicts(self, query: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            cursor = conn.execute(query, params or [])
            columns = [item[0] for item in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]


from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import duckdb

from tradepilot.core.seed_data import INITIAL_POSITIONS, INITIAL_WATCHLIST
from tradepilot.models import (
    Diagnosis,
    Position,
    PositionIn,
    TradeRecord,
    TradeRecordIn,
    TradeRecordResult,
    WatchlistItem,
    WatchlistItemIn,
)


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
                    theme_analysis_json varchar,
                    stock_context_json varchar,
                    market_context_json varchar,
                    expectation_json varchar,
                    profile_scores_json varchar,
                    mainline_score_json varchar,
                    ai_commentary varchar,
                    strategy_version varchar not null,
                    score_config_version varchar not null
                )
                """
            )
            conn.execute("alter table diagnosis_records add column if not exists theme_analysis_json varchar")
            conn.execute("alter table diagnosis_records add column if not exists stock_context_json varchar")
            conn.execute("alter table diagnosis_records add column if not exists market_context_json varchar")
            conn.execute("alter table diagnosis_records add column if not exists expectation_json varchar")
            conn.execute("alter table diagnosis_records add column if not exists profile_scores_json varchar")
            conn.execute("alter table diagnosis_records add column if not exists mainline_score_json varchar")
            conn.execute(
                """
                create table if not exists trade_records (
                    id varchar primary key,
                    stock_code varchar not null,
                    stock_name varchar not null,
                    side varchar not null,
                    price double not null,
                    quantity integer not null,
                    amount double not null,
                    trade_time timestamp not null,
                    execution_type varchar not null,
                    notes varchar,
                    realized_pnl double,
                    position_after_quantity integer not null,
                    position_after_cost_price double,
                    decision_snapshot_json varchar,
                    created_at timestamp not null default current_timestamp
                )
                """
            )
            conn.execute("alter table trade_records add column if not exists decision_snapshot_json varchar")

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
        if not item.stock_name:
            raise ValueError("stock_name is required after name resolution")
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

    def record_trade(
        self,
        item: TradeRecordIn,
        stock_name: str,
        decision_snapshot: dict[str, Any] | None = None,
    ) -> TradeRecordResult:
        record_id = str(uuid.uuid4())
        trade_time = item.trade_time
        amount = round(item.price * item.quantity, 2)
        realized_pnl: float | None = None

        with self.connect() as conn:
            position_row = conn.execute(
                """
                select id, stock_code, stock_name, cost_price, quantity, original_reason, active, opened_at
                from positions
                where stock_code = ?
                """,
                [item.stock_code],
            ).fetchone()

            if item.side == "BUY":
                if position_row and position_row[6] and int(position_row[4]) > 0:
                    existing_quantity = int(position_row[4])
                    existing_cost = float(position_row[3])
                    new_quantity = existing_quantity + item.quantity
                    new_cost = round(
                        (existing_cost * existing_quantity + item.price * item.quantity) / new_quantity,
                        4,
                    )
                    conn.execute(
                        """
                        update positions
                        set stock_name = ?, cost_price = ?, quantity = ?, active = true,
                            original_reason = coalesce(original_reason, ?),
                            updated_at = current_timestamp
                        where stock_code = ?
                        """,
                        [stock_name, new_cost, new_quantity, item.notes, item.stock_code],
                    )
                elif position_row:
                    new_quantity = item.quantity
                    new_cost = round(item.price, 4)
                    conn.execute(
                        """
                        update positions
                        set stock_name = ?, cost_price = ?, quantity = ?, original_reason = ?,
                            active = true, opened_at = current_timestamp, updated_at = current_timestamp
                        where stock_code = ?
                        """,
                        [stock_name, new_cost, new_quantity, item.notes, item.stock_code],
                    )
                else:
                    new_quantity = item.quantity
                    new_cost = round(item.price, 4)
                    conn.execute(
                        """
                        insert into positions (id, stock_code, stock_name, cost_price, quantity, original_reason)
                        values (?, ?, ?, ?, ?, ?)
                        """,
                        [str(uuid.uuid4()), item.stock_code, stock_name, new_cost, new_quantity, item.notes],
                    )
            else:
                if not position_row or not position_row[6] or int(position_row[4]) <= 0:
                    raise ValueError(f"当前没有可卖持仓：{item.stock_code}")

                existing_quantity = int(position_row[4])
                existing_cost = float(position_row[3])
                if item.quantity > existing_quantity:
                    raise ValueError(f"卖出数量 {item.quantity} 超过当前持仓 {existing_quantity}")

                new_quantity = existing_quantity - item.quantity
                new_cost = existing_cost if new_quantity > 0 else existing_cost
                realized_pnl = round((item.price - existing_cost) * item.quantity, 2)
                conn.execute(
                    """
                    update positions
                    set quantity = ?, active = ?, updated_at = current_timestamp
                    where stock_code = ?
                    """,
                    [new_quantity, new_quantity > 0, item.stock_code],
                )

            position_after = conn.execute(
                """
                select id, stock_code, stock_name, cost_price, quantity, original_reason, active, opened_at
                from positions
                where stock_code = ?
                """,
                [item.stock_code],
            ).fetchone()
            position_after_quantity = int(position_after[4]) if position_after else 0
            position_after_cost = float(position_after[3]) if position_after else None

            conn.execute(
                """
                insert into trade_records (
                    id, stock_code, stock_name, side, price, quantity, amount, trade_time,
                    execution_type, notes, realized_pnl, position_after_quantity,
                    position_after_cost_price, decision_snapshot_json
                )
                values (?, ?, ?, ?, ?, ?, ?, coalesce(?, current_timestamp), ?, ?, ?, ?, ?, ?)
                """,
                [
                    record_id,
                    item.stock_code,
                    stock_name,
                    item.side,
                    item.price,
                    item.quantity,
                    amount,
                    trade_time,
                    item.execution_type,
                    item.notes,
                    realized_pnl,
                    position_after_quantity,
                    position_after_cost,
                    json.dumps(decision_snapshot, ensure_ascii=False) if decision_snapshot else None,
                ],
            )

        return TradeRecordResult(
            record=self.get_trade_record(record_id),
            position=self.get_position(item.stock_code),
        )

    def get_trade_record(self, record_id: str) -> TradeRecord:
        rows = self._fetch_dicts(
            """
            select id, stock_code, stock_name, side, price, quantity, amount, trade_time,
                   execution_type, notes, realized_pnl, position_after_quantity,
                   position_after_cost_price, decision_snapshot_json, created_at
            from trade_records
            where id = ?
            """,
            [record_id],
        )
        if not rows:
            raise KeyError(f"Trade record not found: {record_id}")
        return self._trade_record_from_row(rows[0])

    def list_trade_records(self, limit: int = 30) -> list[TradeRecord]:
        rows = self._fetch_dicts(
            """
            select id, stock_code, stock_name, side, price, quantity, amount, trade_time,
                   execution_type, notes, realized_pnl, position_after_quantity,
                   position_after_cost_price, decision_snapshot_json, created_at
            from trade_records
            order by trade_time desc, created_at desc
            limit ?
            """,
            [limit],
        )
        return [self._trade_record_from_row(row) for row in rows]

    def upsert_watchlist_item(self, item: WatchlistItemIn) -> WatchlistItem:
        if not item.stock_name:
            raise ValueError("stock_name is required after name resolution")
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

    def deactivate_watchlist_item(self, stock_code: str) -> dict[str, object]:
        with self.connect() as conn:
            row = conn.execute(
                "select id, stock_name from watchlist_items where stock_code = ? and active = true",
                [stock_code],
            ).fetchone()
            if not row:
                raise KeyError(f"Watchlist item not found: {stock_code}")
            conn.execute(
                """
                update watchlist_items
                set active = false, updated_at = current_timestamp
                where stock_code = ?
                """,
                [stock_code],
            )
        return {"stock_code": stock_code, "stock_name": row[1], "active": False}

    def save_diagnosis(self, diagnosis: Diagnosis) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                insert into diagnosis_records (
                    id, stock_code, stock_name, diagnosis_time, opportunity_score, risk_score,
                    rating, action, explanation, reasons_json, risk_flags_json, quote_json,
                    trade_plan_json, theme_analysis_json, stock_context_json, market_context_json,
                    expectation_json, profile_scores_json, mainline_score_json,
                    ai_commentary, strategy_version, score_config_version
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    json.dumps(diagnosis.theme_analysis, ensure_ascii=False) if diagnosis.theme_analysis else None,
                    json.dumps(diagnosis.stock_context, ensure_ascii=False) if diagnosis.stock_context else None,
                    json.dumps(diagnosis.market_context, ensure_ascii=False) if diagnosis.market_context else None,
                    json.dumps(diagnosis.expectation, ensure_ascii=False) if diagnosis.expectation else None,
                    json.dumps(diagnosis.profile_scores, ensure_ascii=False) if diagnosis.profile_scores else None,
                    json.dumps(diagnosis.mainline_score, ensure_ascii=False) if diagnosis.mainline_score else None,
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

    def _trade_record_from_row(self, row: dict[str, Any]) -> TradeRecord:
        snapshot_json = row.pop("decision_snapshot_json", None)
        snapshot = json.loads(snapshot_json) if snapshot_json else None
        return TradeRecord(**row, decision_snapshot=snapshot)

    def _fetch_dicts(self, query: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            cursor = conn.execute(query, params or [])
            columns = [item[0] for item in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

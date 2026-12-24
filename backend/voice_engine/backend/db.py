"""SQLite connection helper and schema for the reference DukaanOS backend."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    phone TEXT,
    note TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (shop_id, name_key)
);

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    unit TEXT NOT NULL,
    sale_price TEXT,
    purchase_price TEXT,
    stock_qty TEXT NOT NULL,
    low_stock_threshold TEXT NOT NULL DEFAULT '0',
    created_at TEXT NOT NULL,
    UNIQUE (shop_id, name_key)
);

CREATE TABLE IF NOT EXISTS sales (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    customer_id TEXT,
    total_amount TEXT NOT NULL,
    payment_received TEXT NOT NULL,
    payment_mode TEXT,
    note TEXT,
    conversation_id TEXT,
    business_date TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sales_shop_date ON sales (shop_id, business_date);
CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales (shop_id, customer_id);

CREATE TABLE IF NOT EXISTS sale_items (
    id TEXT PRIMARY KEY,
    sale_id TEXT NOT NULL,
    shop_id TEXT NOT NULL,
    product_id TEXT,
    product_name TEXT NOT NULL,
    quantity TEXT NOT NULL,
    unit TEXT,
    unit_price TEXT,
    line_total TEXT
);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items (sale_id);

CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    amount TEXT NOT NULL,
    payment_mode TEXT,
    note TEXT,
    conversation_id TEXT,
    business_date TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_payments_customer ON payments (shop_id, customer_id);
CREATE INDEX IF NOT EXISTS idx_payments_date ON payments (shop_id, business_date);

CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    category TEXT NOT NULL,
    amount TEXT NOT NULL,
    payment_mode TEXT,
    note TEXT,
    conversation_id TEXT,
    business_date TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses (shop_id, business_date);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    delta TEXT NOT NULL,
    reason TEXT NOT NULL,
    ref_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tool_executions (
    idempotency_key TEXT PRIMARY KEY,
    tool_name TEXT NOT NULL,
    shop_id TEXT NOT NULL,
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS turn_requests (
    conversation_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (conversation_id, request_id)
);
"""


class Database:
    """Thin factory of short-lived SQLite connections.

    A file path (not ``:memory:``) is required: each call opens its own
    connection so that the FastAPI worker threads and the pipeline never share
    a connection object. WAL mode lets readers run while a write is in flight.
    """

    def __init__(self, path: str) -> None:
        self.path = str(path)
        if self.path == ":memory:":
            raise ValueError("Use a file path for the SQLite database, not ':memory:'.")
        Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass
        return conn

    def init_schema(self) -> None:
        conn = self.connect()
        try:
            conn.executescript(SCHEMA)
        finally:
            conn.close()

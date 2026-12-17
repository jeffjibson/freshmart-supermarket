"""Database abstraction supporting PostgreSQL (production) and SQLite (local/tests)."""

from contextlib import contextmanager
import os
import sqlite3
from typing import Any, Iterator, Optional

from werkzeug.security import generate_password_hash


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'cashier', 'inventory_manager')),
    password_hash TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    stock_quantity INTEGER NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 10 CHECK (reorder_level >= 0),
    branch_id INTEGER NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    email TEXT,
    loyalty_points INTEGER NOT NULL DEFAULT 0 CHECK (loyalty_points >= 0),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    phone TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    branch_id INTEGER NOT NULL REFERENCES branches(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_cost INTEGER NOT NULL CHECK (unit_cost >= 0),
    status TEXT NOT NULL DEFAULT 'ORDERED',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    received_at TEXT
);

CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_id INTEGER NOT NULL REFERENCES branches(id),
    customer_id INTEGER REFERENCES customers(id),
    subtotal INTEGER NOT NULL CHECK (subtotal >= 0),
    vat_amount INTEGER NOT NULL CHECK (vat_amount >= 0),
    total_amount INTEGER NOT NULL CHECK (total_amount >= 0),
    points_earned INTEGER NOT NULL DEFAULT 0,
    sale_date TEXT NOT NULL DEFAULT (DATE('now')),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    line_total INTEGER NOT NULL CHECK (line_total >= 0)
);
"""

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    role VARCHAR(32) NOT NULL CHECK (role IN ('admin', 'cashier', 'inventory_manager')),
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    token VARCHAR(128) PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS branches (
    id SERIAL PRIMARY KEY,
    code VARCHAR(16) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(150) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    sku VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    category VARCHAR(80) NOT NULL,
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    stock_quantity INTEGER NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 10 CHECK (reorder_level >= 0),
    branch_id INTEGER NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    phone VARCHAR(32) NOT NULL UNIQUE,
    email VARCHAR(120),
    loyalty_points INTEGER NOT NULL DEFAULT 0 CHECK (loyalty_points >= 0),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS suppliers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    contact_email VARCHAR(120) NOT NULL,
    phone VARCHAR(32) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    id SERIAL PRIMARY KEY,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    branch_id INTEGER NOT NULL REFERENCES branches(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_cost INTEGER NOT NULL CHECK (unit_cost >= 0),
    status VARCHAR(20) NOT NULL DEFAULT 'ORDERED',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    received_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sales (
    id SERIAL PRIMARY KEY,
    branch_id INTEGER NOT NULL REFERENCES branches(id),
    customer_id INTEGER REFERENCES customers(id),
    subtotal INTEGER NOT NULL CHECK (subtotal >= 0),
    vat_amount INTEGER NOT NULL CHECK (vat_amount >= 0),
    total_amount INTEGER NOT NULL CHECK (total_amount >= 0),
    points_earned INTEGER NOT NULL DEFAULT 0,
    sale_date DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sale_items (
    id SERIAL PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    line_total INTEGER NOT NULL CHECK (line_total >= 0)
);
"""


class Database:
    """Unified database adapter for PostgreSQL and SQLite."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.is_postgres = database_url.startswith(("postgresql://", "postgres://"))
        if not self.is_postgres:
            if database_url == "sqlite:///:memory:":
                self.sqlite_path = ":memory:"
            elif database_url.startswith("sqlite:///"):
                self.sqlite_path = database_url[len("sqlite:///"):]
            else:
                self.sqlite_path = database_url
        else:
            self.sqlite_path = ""
        self._memory_conn: Optional[sqlite3.Connection] = None

    def _connect(self) -> Any:
        if self.is_postgres:
            import psycopg2  # pylint: disable=import-outside-toplevel
            from psycopg2.extras import RealDictCursor  # pylint: disable=import-outside-toplevel

            return psycopg2.connect(self.database_url, cursor_factory=RealDictCursor)

        if self.sqlite_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
                self._memory_conn.execute("PRAGMA foreign_keys = ON")
            return self._memory_conn

        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def connection(self) -> Iterator[Any]:
        """Yield a managed database connection with commit/rollback handling."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if self.is_postgres or self.sqlite_path != ":memory:":
                conn.close()

    def _adapt_query(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def fetch_all(self, conn: Any, query: str, params: tuple = ()) -> list[dict[str, Any]]:
        """Execute a SELECT query and return all rows as dicts."""
        cur = conn.cursor()
        cur.execute(self._adapt_query(query), params)
        rows = cur.fetchall()
        cur.close()
        return [dict(row) for row in rows]

    def fetch_one(self, conn: Any, query: str, params: tuple = ()) -> Optional[dict[str, Any]]:
        """Execute a SELECT query and return a single row as dict or None."""
        cur = conn.cursor()
        cur.execute(self._adapt_query(query), params)
        row = cur.fetchone()
        cur.close()
        return dict(row) if row is not None else None

    def execute(self, conn: Any, query: str, params: tuple = ()) -> int:
        """Execute an INSERT/UPDATE/DELETE statement and return affected row count."""
        cur = conn.cursor()
        cur.execute(self._adapt_query(query), params)
        count = cur.rowcount
        cur.close()
        return count

    def insert_returning_id(self, conn: Any, query: str, params: tuple = ()) -> int:
        """Execute an INSERT statement and return the newly generated integer ID."""
        cur = conn.cursor()
        if self.is_postgres:
            pg_query = self._adapt_query(query) + " RETURNING id"
            cur.execute(pg_query, params)
            row = cur.fetchone()
            cur.close()
            return int(row["id"])
        cur.execute(query, params)
        last_id = int(cur.lastrowid)
        cur.close()
        return last_id

    def ping(self) -> bool:
        """Check database connectivity."""
        with self.connection() as conn:
            row = self.fetch_one(conn, "SELECT 1 AS ok")
            return bool(row and row.get("ok") == 1)

    def close(self) -> None:
        """Close any cached in-memory SQLite connection."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None

    def initialize(self, seed: bool = True) -> None:
        """Create schema tables and optionally seed initial Kigali FreshMart data."""
        with self.connection() as conn:
            if self.is_postgres:
                cur = conn.cursor()
                # Serialize schema creation and seeding across concurrent workers/replicas
                cur.execute("SELECT pg_advisory_xact_lock(987654321)")
                cur.execute(POSTGRES_SCHEMA)
                cur.close()
            else:
                conn.executescript(SQLITE_SCHEMA)

            if seed:
                self._seed_users(conn)
                self._seed_initial_data(conn)

    def _seed_users(self, conn: Any) -> None:
        existing_users = self.fetch_one(conn, "SELECT COUNT(*) AS cnt FROM users")
        if existing_users and existing_users["cnt"] > 0:
            return

        default_accounts = [
            ("admin", "System Administrator", "admin", os.environ.get("ADMIN_INITIAL_PASSWORD", "admin123")),
            ("cashier", "Branch Cashier", "cashier", os.environ.get("CASHIER_INITIAL_PASSWORD", "cashier123")),
            (
                "inventory",
                "Inventory Manager",
                "inventory_manager",
                os.environ.get("INVENTORY_INITIAL_PASSWORD", "inventory123"),
            ),
        ]
        for username, full_name, role, raw_secret in default_accounts:
            self.execute(
                conn,
                "INSERT INTO users (username, full_name, role, password_hash) VALUES (?, ?, ?, ?)",
                (username, full_name, role, generate_password_hash(raw_secret)),
            )

    def _seed_initial_data(self, conn: Any) -> None:
        existing = self.fetch_one(conn, "SELECT COUNT(*) AS cnt FROM branches")
        if existing and existing["cnt"] > 0:
            return

        branches = [
            ("KH-01", "Kigali Heights", "KG 7 Ave, Kimihurura, Kigali"),
            ("NY-02", "Nyabugogo", "KN 1 Rd, Nyabugogo, Kigali"),
            ("RM-03", "Remera", "KG 11 Ave, Giporoso, Remera, Kigali"),
        ]
        branch_ids: list[int] = []
        for code, name, location in branches:
            bid = self.insert_returning_id(
                conn,
                "INSERT INTO branches (code, name, location) VALUES (?, ?, ?)",
                (code, name, location),
            )
            branch_ids.append(bid)

        products = [
            ("FM-MLK-001", "Inyange Fresh Milk 1L", "Dairy", 1500, 85, 15, branch_ids[0]),
            ("FM-RIC-002", "Basmati Rice 5kg", "Grains", 9500, 42, 10, branch_ids[0]),
            ("FM-OIL-003", "Sunflower Cooking Oil 2L", "Pantry", 6200, 30, 8, branch_ids[0]),
            ("FM-COF-004", "Rwanda Bourbon Coffee 250g", "Beverages", 5500, 24, 6, branch_ids[0]),
            ("FM-AVO-005", "Fresh Hass Avocados (1kg)", "Produce", 1800, 9, 12, branch_ids[1]),
            ("FM-SUG-006", "Kabuye Brown Sugar 2kg", "Pantry", 3400, 50, 10, branch_ids[1]),
            ("FM-TEA-007", "Pfunda Black Tea 200g", "Beverages", 2200, 38, 10, branch_ids[2]),
            ("FM-BRD-008", "Whole Wheat Bakery Loaf", "Bakery", 1600, 18, 8, branch_ids[2]),
        ]
        for sku, name, cat, price, qty, reorder, bid in products:
            self.execute(
                conn,
                """
                INSERT INTO products (sku, name, category, unit_price, stock_quantity, reorder_level, branch_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (sku, name, cat, price, qty, reorder, bid),
            )

        customers = [
            ("Aline Mukamana", "+250788100201", "aline.m@example.rw", 180),
            ("Jean Paul Habimana", "+250788200302", "jp.habimana@example.rw", 620),
            ("Grace Uwase", "+250788300403", "grace.uwase@example.rw", 45),
        ]
        for full_name, phone, email, pts in customers:
            self.execute(
                conn,
                "INSERT INTO customers (full_name, phone, email, loyalty_points) VALUES (?, ?, ?, ?)",
                (full_name, phone, email, pts),
            )

        suppliers = [
            ("Inyange Industries Ltd", "orders@inyange.rw", "+250788400100"),
            ("Kigali Agro Distributors", "supply@kigaliagro.rw", "+250788500200"),
            ("Rwanda Specialty Beverages", "sales@rwandabev.rw", "+250788600300"),
        ]
        for name, email, phone in suppliers:
            self.execute(
                conn,
                "INSERT INTO suppliers (name, contact_email, phone) VALUES (?, ?, ?)",
                (name, email, phone),
            )

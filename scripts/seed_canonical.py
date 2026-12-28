#!/usr/bin/env python3
"""Deterministic seed script for canonical benchmark tables (kv, orders, order_items).

Populates CUBRID with the same data on every run (seed=42).
Dataset size S = 10,000 rows per primary table.

Usage:
    python3 scripts/seed_canonical.py [--size S|M] [--seed 42]
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from datetime import datetime, timedelta

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

SIZES = {
    "S": {"kv": 10_000, "orders": 10_000, "items_per_order_max": 5},
    "M": {"kv": 1_000_000, "orders": 1_000_000, "items_per_order_max": 5},
}

CUBRID_DSN = {
    "host": "localhost",
    "port": 33000,
    "database": "benchdb",
    "user": "dba",
    "password": "",
}


# ---------------------------------------------------------------------------
# Data generators (deterministic via seed)
# ---------------------------------------------------------------------------


def generate_kv_rows(rng: random.Random, count: int):
    """Yield (id, k, v, pad) tuples."""
    for i in range(1, count + 1):
        k = f"key_{i:08d}"
        v = f"val_{i:08d}"
        pad = f"pad_{'x' * (rng.randint(50, 200))}"
        yield (i, k, v, pad)


def generate_orders(rng: random.Random, count: int):
    """Yield (user_id, total, created_at) tuples. id is auto-increment."""
    base_date = datetime(2025, 1, 1)
    max_offset = 90 * 24 * 3600  # 90 days in seconds
    for _ in range(count):
        user_id = rng.randint(1, 1000)
        total = round(rng.uniform(10.0, 999.99), 2)
        offset = rng.randint(0, max_offset)
        created_at = base_date + timedelta(seconds=offset)
        yield (user_id, total, created_at.strftime("%Y-%m-%d %H:%M:%S"))


def generate_order_items(rng: random.Random, order_count: int, max_items: int):
    """Yield (order_id, sku, qty, price) tuples."""
    for order_id in range(1, order_count + 1):
        num_items = rng.randint(1, max_items)
        used_skus: set[str] = set()
        for _ in range(num_items):
            sku = f"SKU-{rng.randint(1, 10000):06d}"
            if sku in used_skus:
                continue
            used_skus.add(sku)
            qty = rng.randint(1, 20)
            price = round(rng.uniform(1.0, 299.99), 2)
            yield (order_id, sku, qty, price)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------


def connect_cubrid():
    """Connect to CUBRID using CUBRIDdb."""
    try:
        import CUBRIDdb

        conn = CUBRIDdb.connect(
            f"CUBRID:{CUBRID_DSN['host']}:{CUBRID_DSN['port']}:{CUBRID_DSN['database']}:::",
            CUBRID_DSN["user"],
            CUBRID_DSN["password"],
        )
        return conn
    except ImportError:
        print("ERROR: CUBRIDdb is not installed", file=sys.stderr)
        return None


def apply_schema(conn):
    """Apply schema/canonical_cubrid.sql."""
    with open("schema/canonical_cubrid.sql") as f:
        sql_content = f.read()

    cursor = conn.cursor()
    for statement in sql_content.split(";"):
        statement = statement.strip()
        if statement:
            try:
                cursor.execute(statement)
            except Exception as e:
                print(f"  Schema warning: {e}")
    conn.commit()
    cursor.close()


def batch_insert(conn, sql: str, rows: list):
    """Insert rows with multi-value INSERT statements of 100 rows each.

    ``INSERT INTO kv (id, k, v, pad) VALUES (?, ?, ?, ?)`` becomes
    ``INSERT INTO kv (id, k, v, pad) VALUES (...), (...), ...``. The batch stays small
    to avoid the SQL length limit.
    """
    cursor = conn.cursor()
    insert_prefix = sql.split("VALUES")[0] + "VALUES "
    row_placeholders = "(" + ", ".join(["?"] * sql.count("?")) + ")"
    batch_size = 100
    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        params = [value for row in batch for value in row]
        cursor.execute(insert_prefix + ", ".join([row_placeholders] * len(batch)), params)
    conn.commit()
    cursor.close()


def seed_database(conn, size_config: dict, seed: int):
    """Seed CUBRID with canonical data."""
    rng = random.Random(seed)

    print(f"\n{'='*60}")
    print(f"Seeding CUBRID (kv={size_config['kv']}, orders={size_config['orders']})")
    print(f"{'='*60}")

    # Apply schema
    print("  Applying schema...", end=" ", flush=True)
    apply_schema(conn)
    print("done")

    # Seed kv table
    print(f"  Seeding kv ({size_config['kv']} rows)...", end=" ", flush=True)
    t0 = time.time()
    kv_rows = list(generate_kv_rows(rng, size_config["kv"]))
    batch_insert(
        conn,
        "INSERT INTO kv (id, k, v, pad) VALUES (?, ?, ?, ?)",
        kv_rows,
    )
    print(f"done ({time.time()-t0:.1f}s)")

    # Seed orders table
    print(f"  Seeding orders ({size_config['orders']} rows)...", end=" ", flush=True)
    t0 = time.time()
    order_rows = list(generate_orders(rng, size_config["orders"]))
    batch_insert(
        conn,
        "INSERT INTO orders (user_id, total, created_at) VALUES (?, ?, ?)",
        order_rows,
    )
    print(f"done ({time.time()-t0:.1f}s)")

    # Seed order_items table
    print("  Seeding order_items...", end=" ", flush=True)
    t0 = time.time()
    item_rows = list(
        generate_order_items(rng, size_config["orders"], size_config["items_per_order_max"])
    )
    batch_insert(
        conn,
        "INSERT INTO order_items (order_id, sku, qty, price) VALUES (?, ?, ?, ?)",
        item_rows,
    )
    print(f"done ({len(item_rows)} rows, {time.time()-t0:.1f}s)")

    # Verify
    cursor = conn.cursor()
    for table in ["kv", "orders", "order_items"]:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"  ✓ {table}: {count} rows")
    cursor.close()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed canonical benchmark tables")
    parser.add_argument("--size", choices=["S", "M"], default="S", help="Dataset size")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    size_config = SIZES[args.size]

    conn = connect_cubrid()
    if conn is None:
        return 1
    try:
        seed_database(conn, size_config, args.seed)
    finally:
        conn.close()

    print("\n✅ Seeding complete!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

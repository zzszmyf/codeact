"""
SQLite Analyst example — a CodeAct agent that queries a SQLite database.

This example demonstrates the full CodeAct pattern:
  1. Create a SQLite database with sample data
  2. Build a preamble with injected query helpers
  3. Create a CodeAct agent with domain-specific instructions
  4. Ask analytical questions and get data-driven answers

Prerequisites:
    export CODEACT_API_KEY="sk-..."

Run:
    python examples/sqlite_analyst.py
"""

import asyncio
import os
import sqlite3
import tempfile

from codeact import CodeActAgent, CodeActConfig, build_sqlite_preamble


def create_sample_db(path: str):
    """Create a sample e-commerce database."""
    conn = sqlite3.connect(path)

    conn.execute("""
        CREATE TABLE products (
            id INTEGER PRIMARY KEY,
            name TEXT,
            category TEXT,
            price REAL,
            stock INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            product_id INTEGER,
            quantity INTEGER,
            order_date TEXT,
            region TEXT
        )
    """)

    products = [
        (1, "Laptop Pro", "Electronics", 1299.00, 45),
        (2, "Wireless Mouse", "Electronics", 29.99, 200),
        (3, "USB-C Hub", "Electronics", 79.99, 120),
        (4, "Office Chair", "Furniture", 349.00, 30),
        (5, "Standing Desk", "Furniture", 599.00, 15),
        (6, "Notebook Set", "Stationery", 24.99, 500),
        (7, "Mechanical Keyboard", "Electronics", 149.00, 80),
        (8, "Monitor 4K", "Electronics", 499.00, 25),
    ]

    orders = [
        (1, 1, 2, "2024-01-15", "North America"),
        (2, 2, 5, "2024-01-16", "Europe"),
        (3, 1, 1, "2024-01-17", "Asia"),
        (4, 4, 3, "2024-01-18", "North America"),
        (5, 5, 1, "2024-01-19", "Europe"),
        (6, 7, 2, "2024-01-20", "Asia"),
        (7, 8, 1, "2024-01-21", "North America"),
        (8, 3, 10, "2024-01-22", "Europe"),
        (9, 6, 20, "2024-01-23", "Asia"),
        (10, 1, 3, "2024-01-24", "North America"),
        (11, 7, 4, "2024-01-25", "Europe"),
        (12, 2, 8, "2024-01-26", "Asia"),
    ]

    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", products)
    conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", orders)
    conn.commit()
    conn.close()
    print(f"Created sample database at: {path}\n")


INSTRUCTIONS = """You are a data analyst for an e-commerce company.
Use exec_python to query the SQLite database and analyze sales data.

## Database Schema

**products**: id, name, category, price, stock
**orders**: id, product_id, quantity, order_date, region

## Guidelines

- Use query() for multi-row results, query_one() for single values
- Use show_table() to print results nicely
- For charts, embed markers like:
  <<<CHART:{"type":"bar","labels":["A","B"],"values":[10,20],"title":"Sales by Category"}>>>
- Always base your analysis on actual query results
- Give concise, insightful answers in English
"""


async def main():
    # Create a temporary sample database
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    create_sample_db(db_path)

    try:
        config = CodeActConfig.from_env()

        # Build the SQLite preamble with our database path
        preamble = build_sqlite_preamble(db_path)

        agent = CodeActAgent(
            config=config,
            instructions=INSTRUCTIONS,
            preamble=preamble,
            name="ECommerceAnalyst",
        )

        questions = [
            "What are the total sales by product category?",
            "Which region generated the most revenue? Show a breakdown.",
            "What products have low stock but high sales? Recommend restocking priorities.",
        ]

        for q in questions:
            print(f"{'='*60}")
            print(f"Q: {q}")
            print(f"{'='*60}")
            reply = await agent.chat(q)
            print(f"A: {reply}\n")

    finally:
        os.unlink(db_path)


if __name__ == "__main__":
    asyncio.run(main())

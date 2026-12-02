"""Execute all analytical SQL queries against ecommerce.db and print formatted results."""

from __future__ import annotations

import sqlite3
from pathlib import Path
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "processed" / "ecommerce.db"
SQL_PATH = PROJECT_ROOT / "sql" / "analytics_queries.sql"


def split_sql_statements(sql_text: str) -> list[tuple[str, str]]:
    """Split SQL file into (title, query) blocks using section header comments."""
    blocks = []
    current_title = "Query"
    current_lines: list[str] = []

    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("-- ") and stripped[3:5].rstrip().endswith("."):
            if current_lines:
                stmt = "\n".join(current_lines).strip()
                if stmt.rstrip(";"):
                    blocks.append((current_title, stmt))
                current_lines = []
            current_title = stripped.lstrip("- ").strip()
        elif stripped.startswith("--") or stripped == "":
            continue
        else:
            current_lines.append(line)

    if current_lines:
        stmt = "\n".join(current_lines).strip()
        if stmt.rstrip(";"):
            blocks.append((current_title, stmt))

    return blocks


def main() -> None:
    sql_text = SQL_PATH.read_text(encoding="utf-8")
    queries = split_sql_statements(sql_text)

    with sqlite3.connect(DB_PATH) as conn:
        for title, query in queries:
            print("=" * 80)
            print(title)
            print("=" * 80)
            df = pd.read_sql_query(query, conn)
            print(df.to_string(index=False))
            print()


if __name__ == "__main__":
    main()


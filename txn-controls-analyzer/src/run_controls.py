"""Run the SQL controls and store their transaction-level exceptions."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "data" / "transactions.db"
SQL_DIR = PROJECT_ROOT / "sql"
CONTROLS = [
    ("duplicates.sql", "duplicate_payment", "5.1"),
    ("threshold_splits.sql", "threshold_split", "6.1"),
    ("missing_fields.sql", "missing_fields", "4.1"),
]


def run_controls() -> int:
    """Refresh ``control_exceptions`` and return the number of detected rows."""
    detected_on = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS control_exceptions (
                case_id TEXT PRIMARY KEY,
                txn_id TEXT NOT NULL,
                rule_triggered TEXT NOT NULL,
                clause_ref TEXT NOT NULL,
                detected_on TEXT NOT NULL
            )
            """
        )
        connection.execute("DELETE FROM control_exceptions")

        exception_rows = []
        for sql_filename, rule_triggered, clause_ref in CONTROLS:
            query = (SQL_DIR / sql_filename).read_text(encoding="utf-8")
            for (txn_id,) in connection.execute(query):
                exception_rows.append(
                    (
                        f"{rule_triggered.upper()}-{txn_id}",
                        txn_id,
                        rule_triggered,
                        clause_ref,
                        detected_on,
                    )
                )

        connection.executemany(
            """
            INSERT INTO control_exceptions
                (case_id, txn_id, rule_triggered, clause_ref, detected_on)
            VALUES (?, ?, ?, ?, ?)
            """,
            exception_rows,
        )
    return len(exception_rows)


if __name__ == "__main__":
    total = run_controls()
    print(f"Stored {total:,} control exceptions in {DATABASE_PATH}.")
"""Generate a reproducible synthetic procure-to-pay transaction dataset."""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from faker import Faker


SEED = 20261208
TRANSACTION_COLUMNS = [
    "txn_id",
    "vendor",
    "amount",
    "date",
    "approver_id",
    "cost_center",
    "invoice_no",
]
ISSUE_COLUMNS = ["issue_type", "txn_id", "related_txn_id", "group_id"]
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"


def _new_transaction(
    txn_id: str,
    vendor: str,
    amount: float,
    transaction_date: date,
    approver_id: str | None,
    cost_center: str,
    invoice_no: str | None,
) -> dict[str, object]:
    """Return a transaction in the format shared by all planted scenarios."""
    return {
        "txn_id": txn_id,
        "vendor": vendor,
        "amount": amount,
        "date": transaction_date.isoformat(),
        "approver_id": approver_id,
        "cost_center": cost_center,
        "invoice_no": invoice_no,
    }


def _write_database(transactions: pd.DataFrame, database_path: Path) -> None:
    """Replace the transactions table with the generated rows."""
    with sqlite3.connect(database_path) as connection:
        connection.execute("DROP TABLE IF EXISTS transactions")
        connection.execute(
            """
            CREATE TABLE transactions (
                txn_id TEXT PRIMARY KEY,
                vendor TEXT NOT NULL,
                amount REAL NOT NULL,
                date TEXT NOT NULL,
                approver_id TEXT,
                cost_center TEXT NOT NULL,
                invoice_no TEXT
            )
            """
        )
        connection.executemany(
            """
            INSERT INTO transactions
                (txn_id, vendor, amount, date, approver_id, cost_center, invoice_no)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            transactions.itertuples(index=False, name=None),
        )


def generate_data(output_dir: str | Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create the transaction database and planted-issue log in ``output_dir``."""
    destination = Path(output_dir) if output_dir is not None else DATA_DIR
    destination.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)
    fake = Faker()
    fake.seed_instance(SEED)
    start_date = date(2025, 1, 1)
    ordinary_count = 4_870
    transactions: list[dict[str, object]] = []
    issues: list[dict[str, str]] = []

    # Unique invoice numbers keep naturally generated rows distinct from planted duplicates.
    for number in range(1, ordinary_count + 1):
        if rng.random() < 0.95:
            amount = round(rng.uniform(100, 9_999.99), 2)
        else:
            amount = round(rng.uniform(10_000, 25_000), 2)
        transactions.append(
            _new_transaction(
                txn_id=f"TXN-{number:05d}",
                vendor=fake.company(),
                amount=amount,
                transaction_date=start_date + timedelta(days=rng.randrange(365)),
                approver_id=f"APP-{rng.randint(1, 25):03d}",
                cost_center=f"CC-{rng.randint(1, 12):03d}",
                invoice_no=f"INV-{number:05d}",
            )
        )

    # Add a second transaction for 30 existing invoices, changing only the transaction ID.
    duplicate_sources = rng.sample(transactions, 30)
    next_number = ordinary_count + 1
    for duplicate_number, source in enumerate(duplicate_sources, start=1):
        duplicate = source.copy()
        duplicate["txn_id"] = f"TXN-{next_number:05d}"
        next_number += 1
        transactions.append(duplicate)
        issues.append(
            {
                "issue_type": "duplicate_payment",
                "txn_id": str(duplicate["txn_id"]),
                "related_txn_id": str(source["txn_id"]),
                "group_id": f"DUP-{duplicate_number:03d}",
            }
        )

    # Each group has three same-vendor payments on consecutive days below the $10,000 limit.
    for group_number in range(1, 21):
        vendor = fake.company()
        first_day = start_date + timedelta(days=rng.randrange(363))
        group_id = f"SPLIT-{group_number:03d}"
        for payment_number in range(3):
            txn_id = f"TXN-{next_number:05d}"
            next_number += 1
            transaction = _new_transaction(
                txn_id=txn_id,
                vendor=vendor,
                amount=round(rng.uniform(9_000, 9_900), 2),
                transaction_date=first_day + timedelta(days=payment_number),
                approver_id=f"APP-{rng.randint(1, 25):03d}",
                cost_center=f"CC-{rng.randint(1, 12):03d}",
                invoice_no=f"SPLIT-INV-{group_number:03d}-{payment_number + 1}",
            )
            transactions.append(transaction)
            issues.append(
                {
                    "issue_type": "threshold_split",
                    "txn_id": txn_id,
                    "related_txn_id": "",
                    "group_id": group_id,
                }
            )

    # Plant exactly 20 missing approvers and 20 missing invoice numbers.
    for missing_number in range(1, 41):
        txn_id = f"TXN-{next_number:05d}"
        next_number += 1
        missing_approver = missing_number <= 20
        transaction = _new_transaction(
            txn_id=txn_id,
            vendor=fake.company(),
            amount=round(rng.uniform(100, 9_999.99), 2),
            transaction_date=start_date + timedelta(days=rng.randrange(365)),
            approver_id=None if missing_approver else f"APP-{rng.randint(1, 25):03d}",
            cost_center=f"CC-{rng.randint(1, 12):03d}",
            invoice_no=None if not missing_approver else f"MISS-INV-{missing_number:03d}",
        )
        transactions.append(transaction)
        issues.append(
            {
                "issue_type": "missing_approver_id" if missing_approver else "missing_invoice_no",
                "txn_id": txn_id,
                "related_txn_id": "",
                "group_id": "",
            }
        )

    transaction_frame = pd.DataFrame(transactions, columns=TRANSACTION_COLUMNS)
    issue_frame = pd.DataFrame(issues, columns=ISSUE_COLUMNS)
    transaction_frame.to_csv(destination / "transactions.csv", index=False)
    issue_frame.to_csv(destination / "planted_issues.csv", index=False)
    _write_database(transaction_frame, destination / "transactions.db")
    return transaction_frame, issue_frame


if __name__ == "__main__":
    generated_transactions, generated_issues = generate_data()
    print(
        f"Generated {len(generated_transactions):,} transactions and "
        f"{len(generated_issues):,} planted-issue records in {DATA_DIR}."
    )
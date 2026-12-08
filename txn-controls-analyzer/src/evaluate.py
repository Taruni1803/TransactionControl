"""Compare control exceptions with planted issues and write detection metrics."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "data" / "transactions.db"
ISSUES_PATH = PROJECT_ROOT / "data" / "planted_issues.csv"
REPORT_PATH = PROJECT_ROOT / "reports" / "detection_metrics.csv"
PLANTED_ISSUE_TYPES = {
    "duplicate_payment": ["duplicate_payment"],
    "threshold_split": ["threshold_split"],
    "missing_fields": ["missing_approver_id", "missing_invoice_no"],
}


def evaluate() -> pd.DataFrame:
    """Write row-level planted, caught, missed, and false-positive counts."""
    planted_issues = pd.read_csv(ISSUES_PATH, keep_default_na=False)
    with sqlite3.connect(DATABASE_PATH) as connection:
        exceptions = pd.read_sql_query(
            "SELECT txn_id, rule_triggered FROM control_exceptions", connection
        )

    metric_rows = []
    for control, issue_types in PLANTED_ISSUE_TYPES.items():
        planted_ids = set(
            planted_issues.loc[
                planted_issues["issue_type"].isin(issue_types), "txn_id"
            ]
        )
        detected_ids = set(
            exceptions.loc[exceptions["rule_triggered"] == control, "txn_id"]
        )
        caught = planted_ids & detected_ids
        planted_count = len(planted_ids)
        metric_rows.append(
            {
                "control": control,
                "planted": planted_count,
                "caught": len(caught),
                "missed": planted_count - len(caught),
                "false_positives": len(detected_ids - planted_ids),
                "detection_rate": round(len(caught) / planted_count, 4)
                if planted_count
                else 0.0,
            }
        )

    metrics = pd.DataFrame(
        metric_rows,
        columns=[
            "control",
            "planted",
            "caught",
            "missed",
            "false_positives",
            "detection_rate",
        ],
    )
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(REPORT_PATH, index=False)
    return metrics


if __name__ == "__main__":
    print(evaluate().to_string(index=False))
    print(f"Saved metrics to {REPORT_PATH}.")
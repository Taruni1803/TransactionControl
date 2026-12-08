import sqlite3

import pandas as pd

from src.generate_data import generate_data


def test_generated_dataset_has_expected_planted_issue_counts(tmp_path):
    transactions, _ = generate_data(tmp_path)
    issues = pd.read_csv(tmp_path / "planted_issues.csv")

    assert len(transactions) == 5_000
    assert transactions["txn_id"].is_unique
    assert issues["issue_type"].value_counts().to_dict() == {
        "threshold_split": 60,
        "duplicate_payment": 30,
        "missing_approver_id": 20,
        "missing_invoice_no": 20,
    }

    split_issues = issues[issues["issue_type"] == "threshold_split"]
    split_transactions = transactions[
        transactions["txn_id"].isin(split_issues["txn_id"])
    ].copy()
    split_transactions["group_id"] = split_transactions["txn_id"].map(
        split_issues.set_index("txn_id")["group_id"]
    )
    assert split_transactions["group_id"].nunique() == 20

    for _, group in split_transactions.groupby("group_id"):
        assert len(group) == 3
        assert group["vendor"].nunique() == 1
        assert group["amount"].between(9_000, 9_900).all()
        group_dates = pd.to_datetime(group["date"])
        assert (group_dates.max() - group_dates.min()).days <= 3
        assert group["amount"].sum() > 10_000

    with sqlite3.connect(tmp_path / "transactions.db") as connection:
        row_count = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    assert row_count == 5_000
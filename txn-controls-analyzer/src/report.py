"""Generate a reader-friendly control summary from recorded metrics."""

from __future__ import annotations

import csv
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = PROJECT_ROOT / "reports" / "detection_metrics.csv"
REPORT_PATH = PROJECT_ROOT / "reports" / "risk_control_summary.md"
REQUIRED_COLUMNS = {
    "control",
    "planted",
    "caught",
    "missed",
    "false_positives",
    "detection_rate",
}

CONTROL_DETAILS = {
    "duplicate_payment": {
        "title": "Duplicate payments",
        "risk": "A vendor invoice could be paid more than once.",
        "objective": "Identify repeat vendor and invoice combinations before duplicate payment proceeds.",
        "test": "Compare normalized vendor and invoice values and flag subsequent matching records.",
        "root_cause": (
            "The synthetic scenario repeats a vendor and invoice combination. In a live process, "
            "this can result from invoice resubmission or incomplete duplicate validation."
        ),
        "remediation": (
            "Hold suspected repeats for review, confirm the underlying obligation, and document "
            "release or recovery decisions."
        ),
        "owner": "Accounts Payable, with Finance Operations oversight",
    },
    "threshold_split": {
        "title": "Potential split transactions",
        "risk": "Related purchases could be divided to avoid the approval authority required for their combined commitment.",
        "objective": "Identify related vendor payments close together so approval is assessed on the combined purchase.",
        "test": "Use a rolling vendor-and-date window to flag clusters of near-limit payment records.",
        "root_cause": (
            "The synthetic scenario groups near-limit payments for the same vendor over a short "
            "period. In a live process, separate requests or invoices can obscure the total commitment."
        ),
        "remediation": (
            "Aggregate related commitments during approval review and investigate flagged clusters "
            "before payment release."
        ),
        "owner": "Procurement and Finance Operations",
    },
    "missing_fields": {
        "title": "Missing approval or invoice information",
        "risk": "A payment may lack evidence of authorization or a traceable vendor invoice.",
        "objective": "Ensure each payment record has the required approver and invoice information.",
        "test": "Flag records where the approver identifier or invoice number is blank or null.",
        "root_cause": (
            "The synthetic scenario contains records with a missing approver identifier or invoice "
            "number. In a live process, incomplete intake or validation can allow such records to proceed."
        ),
        "remediation": (
            "Require the missing evidence before release and add field validation to the payment "
            "intake workflow."
        ),
        "owner": "Accounts Payable and the requesting cost-center owner",
    },
}


def _read_metrics() -> list[dict[str, str]]:
    with METRICS_PATH.open("r", encoding="utf-8-sig", newline="") as metrics_file:
        reader = csv.DictReader(metrics_file)
        missing_columns = REQUIRED_COLUMNS - set(reader.fieldnames or [])
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Detection metrics are missing required columns: {missing}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"No control metrics were found in {METRICS_PATH}.")
    return rows


def _severity(row: dict[str, str]) -> str:
    planted = int(row["planted"])
    missed = int(row["missed"])
    false_positives = int(row["false_positives"])
    if planted == 0:
        return "Not rated"
    if missed > 0:
        return "High"
    if false_positives > 0:
        return "Moderate"
    return "Low"


def _result_text(row: dict[str, str]) -> str:
    return (
        f"Planted: {row['planted']}; caught: {row['caught']}; missed: {row['missed']}; "
        f"false positives: {row['false_positives']}; detection rate: {row['detection_rate']}."
    )


def _build_report(metrics: list[dict[str, str]]) -> str:
    sections = [
        "# Risk and Control Summary",
        "",
        "## Plain-language summary",
        "",
        "This analysis reviews a typical procure-to-pay process using synthetic transaction data. "
        "The controls look for repeat invoice payments, possible split purchases, and missing "
        "approval or invoice information. Results below compare the control exceptions with the "
        "planted test cases in the metrics file. They demonstrate control behavior on this "
        "synthetic dataset and are not evidence about a real organization or payment population.",
        "",
        "## Severity criteria",
        "",
        "High means the control missed at least one planted transaction. Moderate means it missed "
        "none but produced false positives that require review. Low means it missed none and "
        "produced no false positives. Not rated means no planted cases are available for that control.",
        "",
        "## Findings by type",
        "",
    ]

    for row in metrics:
        details = CONTROL_DETAILS.get(
            row["control"],
            {
                "title": row["control"].replace("_", " ").capitalize(),
                "root_cause": "The synthetic test case represents the condition identified by this control.",
                "remediation": "Review flagged records, resolve the underlying condition, and document the decision.",
                "owner": "Finance Operations (suggested control owner)",
            },
        )
        sections.extend(
            [
                f"### {details['title']}",
                "",
                f"**Severity:** {_severity(row)}",
                f"**Metrics:** {_result_text(row)}",
                f"**Root cause:** {details['root_cause']}",
                f"**Remediation:** {details['remediation']}",
                f"**Suggested control owner:** {details['owner']}",
                "",
            ]
        )

    sections.extend(
        [
            "## Risk Control Matrix",
            "",
            "| Risk | Objective | Preventive/detective | Test | Result |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for row in metrics:
        details = CONTROL_DETAILS.get(
            row["control"],
            {
                "risk": "The condition represented by this synthetic control may go undetected.",
                "objective": "Identify and review exceptions for this control.",
                "test": "Evaluate records against the implemented control rule.",
            },
        )
        sections.append(
            f"| {details['risk']} | {details['objective']} | Detective | "
            f"{details['test']} | {_result_text(row)} |"
        )

    sections.extend(
        [
            "",
            "## Procure-to-pay flow and control points",
            "",
            "```mermaid",
            "flowchart TD",
            "    request[Purchase request] --> approval[Approval review]",
            "    approval --> order[Order and receipt confirmation]",
            "    order --> invoice[Invoice received and recorded]",
            "    invoice --> completeness[Required approver and invoice fields check]",
            "    completeness --> duplicate[Vendor and invoice duplicate check]",
            "    duplicate --> split[Related vendor payment review]",
            "    split --> release[Payment release]",
            "    completeness -. missing evidence .-> hold[Hold and return for completion]",
            "    duplicate -. possible repeat .-> investigate[Hold and investigate]",
            "    split -. possible split .-> aggregate[Aggregate commitment and escalate]",
            "    hold --> completeness",
            "    investigate --> release",
            "    aggregate --> approval",
            "```",
            "",
            "## Data governance note",
            "",
            "**Data quality:** The test dataset intentionally includes repeated invoice records, "
            "near-limit related payments, and records missing approver or invoice information. "
            "These conditions are test inputs, not evidence of production data quality.",
            "",
            "**Ownership:** Finance Operations is a suggested steward for control definitions and "
            "exception review. Accounts Payable should own invoice-field quality, while the "
            "requesting cost-center owner should confirm approval evidence. These are proposed "
            "responsibilities for this learning project.",
            "",
            "**Assumptions:** Vendor and invoice values are treated as the identifiers for repeat "
            "payment review. The split-payment detector treats nearby payments to the same vendor "
            "as candidates for review, rather than proof of intent. Missing values are interpreted "
            "as absent approval or invoice evidence.",
            "",
            "**Limitations:** The results are measured against known planted transaction rows and "
            "do not establish the performance of a live payment process. The synthetic records do "
            "not model supporting documents, actual authorization hierarchies, payment status, "
            "or investigative outcomes. Split-payment metrics count affected transaction rows, "
            "not distinct purchase decisions. Review the underlying records before treating any "
            "exception as a confirmed policy breach.",
            "",
        ]
    )
    return "\n".join(sections)


def generate_report() -> Path:
    """Write the summary report and return its path."""
    metrics = _read_metrics()
    report_text = _build_report(metrics)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    return REPORT_PATH


if __name__ == "__main__":
    print(f"Saved risk and control summary to {generate_report()}.")
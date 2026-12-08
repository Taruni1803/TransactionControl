# Risk and Control Summary

## Plain-language summary

This analysis reviews a typical procure-to-pay process using synthetic transaction data. The controls look for repeat invoice payments, possible split purchases, and missing approval or invoice information. Results below compare the control exceptions with the planted test cases in the metrics file. They demonstrate control behavior on this synthetic dataset and are not evidence about a real organization or payment population.

## Severity criteria

High means the control missed at least one planted transaction. Moderate means it missed none but produced false positives that require review. Low means it missed none and produced no false positives. Not rated means no planted cases are available for that control.

## Findings by type

### Duplicate payments

**Severity:** Low
**Metrics:** Planted: 30; caught: 30; missed: 0; false positives: 0; detection rate: 1.0.
**Root cause:** The synthetic scenario repeats a vendor and invoice combination. In a live process, this can result from invoice resubmission or incomplete duplicate validation.
**Remediation:** Hold suspected repeats for review, confirm the underlying obligation, and document release or recovery decisions.
**Suggested control owner:** Accounts Payable, with Finance Operations oversight

### Potential split transactions

**Severity:** Low
**Metrics:** Planted: 60; caught: 60; missed: 0; false positives: 0; detection rate: 1.0.
**Root cause:** The synthetic scenario groups near-limit payments for the same vendor over a short period. In a live process, separate requests or invoices can obscure the total commitment.
**Remediation:** Aggregate related commitments during approval review and investigate flagged clusters before payment release.
**Suggested control owner:** Procurement and Finance Operations

### Missing approval or invoice information

**Severity:** Low
**Metrics:** Planted: 40; caught: 40; missed: 0; false positives: 0; detection rate: 1.0.
**Root cause:** The synthetic scenario contains records with a missing approver identifier or invoice number. In a live process, incomplete intake or validation can allow such records to proceed.
**Remediation:** Require the missing evidence before release and add field validation to the payment intake workflow.
**Suggested control owner:** Accounts Payable and the requesting cost-center owner

## Risk Control Matrix

| Risk | Objective | Preventive/detective | Test | Result |
| --- | --- | --- | --- | --- |
| A vendor invoice could be paid more than once. | Identify repeat vendor and invoice combinations before duplicate payment proceeds. | Detective | Compare normalized vendor and invoice values and flag subsequent matching records. | Planted: 30; caught: 30; missed: 0; false positives: 0; detection rate: 1.0. |
| Related purchases could be divided to avoid the approval authority required for their combined commitment. | Identify related vendor payments close together so approval is assessed on the combined purchase. | Detective | Use a rolling vendor-and-date window to flag clusters of near-limit payment records. | Planted: 60; caught: 60; missed: 0; false positives: 0; detection rate: 1.0. |
| A payment may lack evidence of authorization or a traceable vendor invoice. | Ensure each payment record has the required approver and invoice information. | Detective | Flag records where the approver identifier or invoice number is blank or null. | Planted: 40; caught: 40; missed: 0; false positives: 0; detection rate: 1.0. |

## Procure-to-pay flow and control points

```mermaid
flowchart TD
    request[Purchase request] --> approval[Approval review]
    approval --> order[Order and receipt confirmation]
    order --> invoice[Invoice received and recorded]
    invoice --> completeness[Required approver and invoice fields check]
    completeness --> duplicate[Vendor and invoice duplicate check]
    duplicate --> split[Related vendor payment review]
    split --> release[Payment release]
    completeness -. missing evidence .-> hold[Hold and return for completion]
    duplicate -. possible repeat .-> investigate[Hold and investigate]
    split -. possible split .-> aggregate[Aggregate commitment and escalate]
    hold --> completeness
    investigate --> release
    aggregate --> approval
```

## Data governance note

**Data quality:** The test dataset intentionally includes repeated invoice records, near-limit related payments, and records missing approver or invoice information. These conditions are test inputs, not evidence of production data quality.

**Ownership:** Finance Operations is a suggested steward for control definitions and exception review. Accounts Payable should own invoice-field quality, while the requesting cost-center owner should confirm approval evidence. These are proposed responsibilities for this learning project.

**Assumptions:** Vendor and invoice values are treated as the identifiers for repeat payment review. The split-payment detector treats nearby payments to the same vendor as candidates for review, rather than proof of intent. Missing values are interpreted as absent approval or invoice evidence.

**Limitations:** The results are measured against known planted transaction rows and do not establish the performance of a live payment process. The synthetic records do not model supporting documents, actual authorization hierarchies, payment status, or investigative outcomes. Split-payment metrics count affected transaction rows, not distinct purchase decisions. Review the underlying records before treating any exception as a confirmed policy breach.

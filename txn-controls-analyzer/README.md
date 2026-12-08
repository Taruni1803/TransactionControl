# Transaction Controls & Policy Compliance Analyzer

An independent portfolio project demonstrating Python, SQL, data analysis, internal controls testing, data governance, and local GenAI concepts for entry-level Risk & Compliance roles. It analyzes a typical procure-to-pay process using generated transaction data.

**All data and policy in this project are synthetic and fictional.**

## Project Contents

- `src/generate_data.py` creates the reproducible transaction data, planted issue log, and SQLite database.
- `sql/` contains SQL checks for duplicate invoices, possible split transactions, and missing fields.
- `src/run_controls.py` runs those checks and stores results in `control_exceptions`.
- `src/evaluate.py` compares detected transaction rows with the planted issue log and writes `reports/detection_metrics.csv`.
- `src/policy_check.py` maps exceptions to policy clauses using TF-IDF and deterministic rules, with local Ollama available for ambiguous cases.
- `src/report.py` creates `reports/risk_control_summary.md` from the detection metrics.
- `policy/policy.md` is a fictional example expense and payment policy.
- `tests/` contains pytest checks for the generated dataset and planted scenarios.

## Setup and Run

Use Python 3.10 or newer. From the project directory, create and activate a virtual environment, then install the listed dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Run the workflow in order:

```powershell
python src/generate_data.py
python src/run_controls.py
python src/evaluate.py
python src/policy_check.py
python src/report.py
python -m pytest -q
```

The generator uses a fixed random seed, so repeated runs recreate the same synthetic population. It writes transaction and planted-issue CSV files plus `data/transactions.db`. The control runner refreshes the database's `control_exceptions` table. Evaluation and reporting write their outputs under `reports/`.

### Optional Local Ollama

Known control types use deterministic rule-to-clause mappings. Ollama is used only when a policy match is ambiguous. To enable that fallback, install and start Ollama locally, download the configured model, and leave the Ollama API available at its default local endpoint:

```powershell
ollama pull llama3.2:3b
```

The default model is `llama3.2:3b`. Set `OLLAMA_MODEL` to use another locally available model, or `OLLAMA_URL` to change the API endpoint. Successful validated responses are cached in `data/policy_llm_cache.json`; unvalidated results are marked for human review.

## Method

The data generator creates transaction records with vendor, amount, date, approver, cost center, and invoice fields. It plants known duplicate-payment rows, groups of related near-limit payments, and records missing required approval or invoice information. SQLite stores the generated transactions.

The SQL controls detect repeat vendor/invoice combinations, use rolling date-window functions to identify possible split-payment clusters, and flag blank or null required fields. These are exception indicators for review, not determinations of intent or policy violations. Evaluation compares exception transaction IDs with the planted issue log. Split-payment metrics count affected transaction rows, not distinct groups.

The policy checker splits the fictional policy into numbered clauses, retrieves candidates with TF-IDF, and applies explicit mappings for known rules. Ambiguous cases may be sent to the local Ollama model. Notes are checked for the expected fields and a valid policy reference before they are saved.

## Current Results

The values below are from the current `reports/detection_metrics.csv` output:

| Control | Planted rows | Caught | Missed | False positives | Detection rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Duplicate payments | 30 | 30 | 0 | 0 | 1.0 |
| Potential split transactions | 60 | 60 | 0 | 0 | 1.0 |
| Missing approval or invoice information | 40 | 40 | 0 | 0 | 1.0 |

These are results against deliberately planted cases in the synthetic data. They show that the current rules detected the known test rows; they do not measure performance on real transactions. The detailed findings, control matrix, process flow, and governance notes are in [`reports/risk_control_summary.md`](reports/risk_control_summary.md).

## Limitations

- The dataset, policy, identifiers, vendors, and test outcomes are fictional; no real supplier records or business documents are represented.
- A matching invoice or a cluster of nearby payments is a risk indicator requiring investigation, not proof of duplicate payment or intentional splitting.
- The current data does not model purchase-order and receipt attachments, actual payment status, delegated-authority records, or complete segregation-of-duties relationships.
- Detection results cover planted rows and the current rule definitions only. They do not establish effectiveness across other transaction patterns or operating environments.
- Policy notes from an LLM are suggestions. Clause validation and caching improve consistency but do not replace human review, especially for ambiguous or invalid responses.

## Next Steps

- Add synthetic purchase-order, receipt, payment-status, and approver-authority data to exercise more of the procure-to-pay lifecycle.
- Extend tests for false positives, missed cases, malformed policy notes, Ollama timeouts, and cache reuse.
- Compare rule behavior across additional deterministic datasets and document how each control's thresholds are configured.
- Add a review workflow that records investigation outcomes and control-owner decisions without treating an alert as a confirmed breach.
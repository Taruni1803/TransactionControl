"""Match control exceptions to policy clauses and explain the match."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


PROJECT_ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = PROJECT_ROOT / "policy" / "policy.md"
DATABASE_PATH = PROJECT_ROOT / "data" / "transactions.db"
CACHE_PATH = PROJECT_ROOT / "data" / "policy_llm_cache.json"
REPORT_PATH = PROJECT_ROOT / "reports" / "policy_notes.json"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
REQUIRED_NOTE_KEYS = {"case_id", "clause_ref", "explanation", "confidence"}

SECTION_PATTERN = re.compile(r"^##\s+(\d+(?:\.\d+)*)\.\s+(.+?)\s*$")
SUBCLAUSE_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)*)\s+(.+?)\s*$")

# These control labels have a direct, explainable match in the fictional policy.
RULE_MAPPINGS = {
    "duplicate_payment": (
        "5.1",
        "The vendor and invoice combination was flagged as a possible repeat payment.",
    ),
    "threshold_split": (
        "6.1",
        "Related vendor payments may have been divided to avoid the approval limit.",
    ),
    "missing_fields": (
        "4.1",
        "The payment record is missing required invoice or approver information.",
    ),
}


def split_policy_into_clauses(policy_text: str) -> list[dict[str, str]]:
    """Split numbered policy headings and subclauses into searchable records."""
    clauses: list[dict[str, str]] = []
    current_ref: str | None = None
    current_parts: list[str] = []

    def save_current() -> None:
        if current_ref is not None:
            clauses.append(
                {"clause_ref": current_ref, "text": " ".join(current_parts).strip()}
            )

    for line in policy_text.splitlines():
        section_match = SECTION_PATTERN.match(line)
        subclause_match = SUBCLAUSE_PATTERN.match(line)
        match = section_match or subclause_match
        if match:
            save_current()
            current_ref = match.group(1)
            current_parts = [f"{current_ref} {match.group(2)}"]
        elif current_ref is not None and line.strip():
            current_parts.append(line.strip())

    save_current()
    return clauses


def _read_exceptions() -> list[dict[str, Any]]:
    """Load exception details and transaction context from SQLite."""
    with sqlite3.connect(DATABASE_PATH) as connection:
        cursor = connection.execute(
            """
            SELECT
                exception.case_id,
                exception.txn_id,
                exception.rule_triggered,
                exception.clause_ref,
                txn.vendor,
                txn.amount,
                txn.date,
                txn.approver_id,
                txn.invoice_no,
                txn.cost_center
            FROM control_exceptions AS exception
            LEFT JOIN transactions AS txn
                ON txn.txn_id = exception.txn_id
            ORDER BY exception.case_id
            """
        )
        column_names = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
    return [dict(zip(column_names, row)) for row in rows]


def _build_retriever(clauses: list[dict[str, str]]) -> tuple[TfidfVectorizer, Any]:
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    clause_vectors = vectorizer.fit_transform([clause["text"] for clause in clauses])
    return vectorizer, clause_vectors


def _retrieve_clauses(
    exception: dict[str, Any],
    clauses: list[dict[str, str]],
    vectorizer: TfidfVectorizer,
    clause_vectors: Any,
) -> list[dict[str, Any]]:
    rule_terms = str(exception["rule_triggered"]).replace("_", " ")
    context_terms = " ".join(
        str(exception.get(field) or "")
        for field in ("vendor", "amount", "date", "approver_id", "invoice_no", "cost_center")
    )
    query = f"{rule_terms} transaction policy control {context_terms}"
    query_vector = vectorizer.transform([query])
    scores = cosine_similarity(query_vector, clause_vectors).ravel()
    ranked_indexes = scores.argsort()[::-1]
    return [
        {
            "clause_ref": clauses[index]["clause_ref"],
            "text": clauses[index]["text"],
            "similarity": float(scores[index]),
        }
        for index in ranked_indexes[:5]
    ]


def _is_confident_retrieval(candidates: list[dict[str, Any]]) -> bool:
    if not candidates or candidates[0]["similarity"] < 0.2:
        return False
    second_score = candidates[1]["similarity"] if len(candidates) > 1 else 0.0
    return candidates[0]["similarity"] - second_score >= 0.05


def _validate_note(note: Any, case_id: str, valid_clause_refs: set[str]) -> tuple[bool, str]:
    if not isinstance(note, dict) or set(note) != REQUIRED_NOTE_KEYS:
        return False, "The note does not match the required JSON fields."
    if note["case_id"] != case_id:
        return False, "The note case_id does not match the exception."
    if not isinstance(note["clause_ref"], str) or note["clause_ref"] not in valid_clause_refs:
        return False, "The clause_ref does not exist in policy.md."
    if not isinstance(note["explanation"], str) or not note["explanation"].strip():
        return False, "The explanation must be a non-empty string."
    confidence = note["confidence"]
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        return False, "Confidence must be a number between 0 and 1."
    return True, ""


def _load_cache() -> dict[str, str]:
    if not CACHE_PATH.exists():
        return {}
    try:
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return cached if isinstance(cached, dict) else {}


def _cache_key(prompt: str) -> str:
    return hashlib.sha256(f"{OLLAMA_MODEL}\n{prompt}".encode("utf-8")).hexdigest()


def _save_cache(cache: dict[str, str]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def _request_ollama(prompt: str) -> str:
    payload = json.dumps(
        {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json"}
    ).encode("utf-8")
    request = Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    model_text = result.get("response")
    if not isinstance(model_text, str):
        raise ValueError("Ollama response did not contain text in its 'response' field.")
    return model_text


def _llm_prompt(
    exception: dict[str, Any], candidates: list[dict[str, Any]], clauses: list[dict[str, str]]
) -> str:
    clause_options = "\n".join(
        f"{candidate['clause_ref']}: {candidate['text']}"
        for candidate in candidates
    )
    allowed_refs = ", ".join(clause["clause_ref"] for clause in clauses)
    exception_context = json.dumps(exception, default=str, sort_keys=True)
    return (
        "Choose the single policy clause most relevant to this control exception. "
        "Return only a JSON object with exactly these fields: case_id (string), "
        "clause_ref (string), explanation (string), confidence (number from 0 to 1). "
        f"Use case_id exactly as {exception['case_id']!r}. "
        f"clause_ref must be one of: {allowed_refs}.\n"
        f"Exception: {exception_context}\n"
        f"TF-IDF clause candidates:\n{clause_options}"
    )


def _parse_llm_note(response_text: str) -> dict[str, Any]:
    parsed = json.loads(response_text)
    if not isinstance(parsed, dict):
        raise ValueError("The model response must be a JSON object.")
    return parsed


def _needs_review(case_id: str, reason: str) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "clause_ref": None,
        "explanation": f"Needs human review: {reason}",
        "confidence": 0.0,
    }


def _llm_note(
    exception: dict[str, Any],
    candidates: list[dict[str, Any]],
    clauses: list[dict[str, str]],
    cache: dict[str, str],
    valid_clause_refs: set[str],
) -> dict[str, Any]:
    prompt = _llm_prompt(exception, candidates, clauses)
    last_error = "The model response could not be validated."

    # One initial attempt and one repair attempt; successful raw responses are cached.
    for attempt in range(2):
        attempt_prompt = prompt
        if attempt == 1:
            attempt_prompt = (
                f"{prompt}\nYour previous response failed validation: {last_error} "
                "Return a corrected JSON object with exactly the requested fields."
            )

        key = _cache_key(attempt_prompt)
        response_text = cache.get(key)
        try:
            if response_text is None:
                response_text = _request_ollama(attempt_prompt)
            note = _parse_llm_note(response_text)
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as error:
            last_error = str(error)
            continue

        is_valid, last_error = _validate_note(
            note, str(exception["case_id"]), valid_clause_refs
        )
        if is_valid:
            cache[key] = response_text
            return note

    return _needs_review(str(exception["case_id"]), last_error)


def check_policy() -> dict[str, Any]:
    """Create validated policy notes for each stored control exception."""
    policy_text = POLICY_PATH.read_text(encoding="utf-8")
    clauses = split_policy_into_clauses(policy_text)
    valid_clause_refs = {clause["clause_ref"] for clause in clauses}
    vectorizer, clause_vectors = _build_retriever(clauses)
    exceptions = _read_exceptions()
    cache = _load_cache()
    notes: list[dict[str, Any]] = []

    for exception in exceptions:
        # Retrieve relevant clauses first, then prefer deterministic mappings when available.
        candidates = _retrieve_clauses(exception, clauses, vectorizer, clause_vectors)
        rule_mapping = RULE_MAPPINGS.get(str(exception["rule_triggered"]))
        if rule_mapping is not None:
            clause_ref, explanation = rule_mapping
            note = {
                "case_id": str(exception["case_id"]),
                "clause_ref": clause_ref,
                "explanation": explanation,
                "confidence": 0.99,
            }
        elif _is_confident_retrieval(candidates):
            best_match = candidates[0]
            note = {
                "case_id": str(exception["case_id"]),
                "clause_ref": best_match["clause_ref"],
                "explanation": (
                    "TF-IDF matched the exception context to this policy clause."
                ),
                "confidence": round(best_match["similarity"], 4),
            }
        else:
            note = _llm_note(
                exception,
                candidates,
                clauses,
                cache,
                valid_clause_refs,
            )

        is_valid, validation_error = _validate_note(
            note, str(exception["case_id"]), valid_clause_refs
        )
        if not is_valid and not note["explanation"].startswith("Needs human review:"):
            note = _needs_review(str(exception["case_id"]), validation_error)
        notes.append(note)

    _save_cache(cache)
    valid_count = sum(
        _validate_note(note, str(note["case_id"]), valid_clause_refs)[0]
        for note in notes
    )
    result = {
        "counts": {"valid": valid_count, "invalid": len(notes) - valid_count},
        "notes": notes,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    report = check_policy()
    print(
        f"Saved {len(report['notes']):,} policy notes to {REPORT_PATH} "
        f"({report['counts']['valid']:,} valid, {report['counts']['invalid']:,} invalid)."
    )
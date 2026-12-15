#!/usr/bin/env python3
"""DSA210 — local validation of the CSV produced by bank_pdf_extract_v2.py.

Runs completely offline with Python's standard library. Input/output contain
PRIVATE financial information; NEVER commit them to GitHub.

Purpose: structural and logical validation, not automatic certification of PDF
amounts. Human review and spot-checking against original PDFs remain necessary.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED = {
    "statement_index", "page", "row_number", "date", "transaction_type",
    "statement_section", "merchant_or_description", "charged_amount_try_candidate",
    "money_tokens", "possible_duplicate", "source_line_private",
}
MONEY = re.compile(r"(?<!\d)(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}[+-]?(?!\d)")
INSTALLMENT = re.compile(
    r"(?P<part>(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})\s*[xX×]\s*"
    r"(?P<n>\d+)\s*=\s*(?P<total>(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})"
)
INSTALLMENT_NO = re.compile(r"\b(?P<k>\d+)\s*\.\s*taksit\b", re.IGNORECASE)
REFUND_WORDS = ("iade", "iptal", "refund", "chargeback", "ters islem")
FEE_WORDS = ("faiz", "kart aidat", "uyelik ucreti", "gecikme ucreti", "nakit avans")
FIELDS_ADDED = [
    "row_id", "merchant_key", "merchant_canonical", "amount_try_decimal",
    "amount_sign", "inferred_kind", "installment_number", "installment_count",
    "original_purchase_total_try", "installment_consistency", "duplicate_group",
    "validation_status", "review_reasons", "include_in_purchase_rows_provisional",
    "manual_decision", "analysis_signed_amount_try",
]


def fold(text: str) -> str:
    text = text.replace("İ", "I").replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def merchant_key(raw: str) -> str:
    """Deliberately conservative: normalize spelling, not business identity."""
    cleaned = fold(raw)
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    return " ".join(cleaned.split()).upper()


def parse_try(raw: str) -> tuple[Decimal | None, str]:
    value = raw.strip()
    if not MONEY.fullmatch(value):
        return None, "invalid"
    sign = "+" if value.endswith("+") else "-" if value.endswith("-") else "none"
    if sign != "none":
        value = value[:-1]
    try:
        number = Decimal(value.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None, "invalid"
    return number, sign


def row_id(row: dict[str, str]) -> str:
    return f"S{row['statement_index']}_P{row['page']}_R{row['row_number']}"


def safe_for_excel(value: str) -> str:
    # Prevent a merchant description from being executed as a spreadsheet formula.
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            out = dict(row)
            for col in ("merchant_or_description", "source_line_private", "merchant_canonical"):
                if col in out:
                    out[col] = safe_for_excel(str(out[col]))
            writer.writerow(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline bank-transaction CSV validation")
    ap.add_argument("input_csv", type=Path, help="transactions_private_REVIEW.csv from v2")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: beside input in validation_private)")
    args = ap.parse_args()
    if not args.input_csv.is_file():
        ap.error(f"CSV not found: {args.input_csv}")
    target = args.out or args.input_csv.parent / "validation_private"
    target.mkdir(parents=True, exist_ok=True)

    with args.input_csv.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        input_fields = reader.fieldnames or []
        missing = REQUIRED.difference(input_fields)
        if missing:
            ap.error("Input does not match bank_pdf_extract_v2.py; missing columns: " + ", ".join(sorted(missing)))
        rows = list(reader)
    if not rows:
        ap.error("The input CSV contains no records")

    alias_path = target / "merchant_aliases_PRIVATE.csv"
    alias_map: dict[str, str] = {}
    if alias_path.exists():
        with alias_path.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                key = r.get("merchant_key", "").strip()
                canonical = r.get("canonical_merchant", "").strip()
                if key and canonical:
                    alias_map[key] = canonical

    counts = Counter()
    merchant_counts = Counter()
    merchant_example: dict[str, str] = {}
    duplicate_groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    seen_ids = set()
    months = Counter()
    valid_dates = set()
    unusual_types = Counter()

    for r in rows:
        counts["input_rows"] += 1
        rid = row_id(r)
        r["row_id"] = rid
        if rid in seen_ids:
            counts["duplicated_row_ids"] += 1
        seen_ids.add(rid)
        reasons: list[str] = []
        dt = r.get("date", "").strip()
        try:
            parsed_date = date.fromisoformat(dt)
            months[dt[:7]] += 1
            valid_dates.add(dt)
        except ValueError:
            reasons.append("invalid_date")
            counts["invalid_date_rows"] += 1

        key = merchant_key(r["merchant_or_description"])
        r["merchant_key"] = key
        r["merchant_canonical"] = alias_map.get(key, key)
        if not key:
            reasons.append("empty_merchant")
        else:
            merchant_counts[key] += 1
            merchant_example.setdefault(key, r["merchant_or_description"])

        amount, sign = parse_try(r["charged_amount_try_candidate"])
        r["amount_sign"] = sign
        r["amount_try_decimal"] = f"{amount:.2f}" if amount is not None else ""
        if amount is None or amount <= 0:
            reasons.append("invalid_or_nonpositive_amount")
            counts["invalid_amount_rows"] += 1

        src = r["source_line_private"]
        tokens = MONEY.findall(src)
        try:
            claimed_count = int(r["money_tokens"])
        except ValueError:
            claimed_count = -1
        if len(tokens) != claimed_count:
            reasons.append("source_money_token_count_mismatch")
        if not tokens or tokens[-1] != r["charged_amount_try_candidate"].strip():
            reasons.append("amount_not_last_money_token_in_source")
        if len(tokens) > 2 and r["transaction_type"] != "installment_review":
            reasons.append("unusual_multiple_money_tokens")
        if len(tokens) == 2 and r["transaction_type"] == "purchase_candidate":
            counts["two_money_token_purchase_rows"] += 1

        source_low = fold(src)
        source_type = r["transaction_type"]
        if source_type == "payment_exclude":
            kind = "payment"
        elif sign == "+" or source_type == "refund_review" or any(w in source_low for w in REFUND_WORDS):
            kind = "possible_credit"
            reasons.append("credit_requires_confirmation")
        elif source_type == "installment_review" or "taksit" in source_low:
            kind = "installment_charge"
            reasons.append("installment_requires_policy_review")
        elif source_type == "fee_review" or any(w in source_low for w in FEE_WORDS):
            kind = "fee_or_interest"
            reasons.append("nonpurchase_fee_requires_review")
        elif source_type == "purchase_candidate":
            kind = "purchase"
        else:
            kind = "unknown"
            reasons.append("unknown_transaction_type")
            unusual_types[source_type] += 1
        r["inferred_kind"] = kind
        counts["kind_" + kind] += 1
        if kind == "possible_credit":
            counts["nonpayment_positive_sign_credits"] += (sign == "+")

        match = INSTALLMENT.search(src)
        r["installment_number"] = ""
        r["installment_count"] = ""
        r["original_purchase_total_try"] = ""
        r["installment_consistency"] = "not_applicable"
        if match:
            first, _ = parse_try(match.group("part"))
            total, _ = parse_try(match.group("total"))
            n = int(match.group("n"))
            k_match = INSTALLMENT_NO.search(source_low)
            k = int(k_match.group("k")) if k_match else None
            r["installment_number"] = str(k) if k is not None else ""
            r["installment_count"] = str(n)
            r["original_purchase_total_try"] = f"{total:.2f}" if total is not None else ""
            if n < 2 or n > 60 or not (first and total and amount) or k is None or not (1 <= k <= n):
                r["installment_consistency"] = "needs_review"
                reasons.append("malformed_installment_detail")
            elif abs((first * n) - total) > Decimal("0.06") or abs(first - amount) > Decimal("0.02"):
                r["installment_consistency"] = "needs_review"
                reasons.append("installment_amount_or_total_inconsistent")
            else:
                r["installment_consistency"] = "arithmetically_consistent"
                counts["installment_arithmetic_ok"] += 1
        elif kind == "installment_charge":
            reasons.append("missing_installment_detail")

        # Treat matching date + strictly normalized descriptor + amount as a review cue.
        # Never automatically drop a row; identical same-day purchases can be genuine.
        if dt and key and amount is not None and kind != "payment":
            duplicate_groups[(dt, key, r["charged_amount_try_candidate"].strip())].append(r)
        r["_reasons"] = reasons

    dup_serial = 0
    for group in duplicate_groups.values():
        if len(group) <= 1:
            continue
        dup_serial += 1
        for r in group:
            r["duplicate_group"] = f"D{dup_serial:03d}"
            r["_reasons"].append("possible_same_day_duplicate")
            counts["rows_in_possible_duplicate_groups"] += 1
    counts["possible_duplicate_groups"] = dup_serial

    critical = {"invalid_date", "invalid_or_nonpositive_amount", "source_money_token_count_mismatch",
                "amount_not_last_money_token_in_source", "unusual_multiple_money_tokens",
                "empty_merchant", "unknown_transaction_type", "possible_same_day_duplicate",
                "credit_requires_confirmation", "installment_requires_policy_review",
                "nonpurchase_fee_requires_review", "missing_installment_detail",
                "malformed_installment_detail", "installment_amount_or_total_inconsistent"}
    manual_review: list[dict[str, str]] = []
    for r in rows:
        kind = r["inferred_kind"]
        if kind == "payment":
            status = "excluded_payment"
        elif critical.intersection(r["_reasons"]):
            status = "manual_review"
        else:
            status = "provisional_purchase"
        r["validation_status"] = status
        r["include_in_purchase_rows_provisional"] = "1" if status == "provisional_purchase" else "0"
        r["review_reasons"] = ";".join(sorted(set(r.pop("_reasons"))))
        counts["status_" + status] += 1
        if status == "manual_review":
            review = dict(r)
            review.update({"decision": "", "corrected_charge_try": "", "canonical_merchant_override": "", "review_notes": ""})
            manual_review.append(review)

    # Preserve a human-edited review file from prior runs rather than overwriting decisions.
    review_path = target / "manual_review_PRIVATE.csv"
    if review_path.exists():
        existing: dict[str, dict[str, str]] = {}
        with review_path.open(encoding="utf-8-sig", newline="") as fh:
            for line in csv.DictReader(fh):
                existing[line.get("row_id", "")] = line
        for r in manual_review:
            old = existing.get(r["row_id"], {})
            if old.get("source_line_private") == r.get("source_line_private"):
                for c in ("decision", "corrected_charge_try", "canonical_merchant_override", "review_notes"):
                    r[c] = old.get(c, "")

    # Optional second pass: apply decisions from the review sheet on rerun.
    # Explicit human decisions are necessary for credits/instalments/duplicates.
    by_id = {r["row_id"]: r for r in rows}
    approved_decisions = {"keep": "purchase", "installment": "installment_charge",
                          "credit": "credit", "exclude": "excluded"}
    for r in rows:
        r["manual_decision"] = ""
        r["analysis_signed_amount_try"] = (
            r["amount_try_decimal"] if r["validation_status"] == "provisional_purchase" else ""
        )
    for review in manual_review:
        decision = review.get("decision", "").strip().lower()
        if not decision:
            continue
        row = by_id[review["row_id"]]
        if decision not in approved_decisions:
            counts["invalid_manual_decisions"] += 1
            continue
        correct_amount = review.get("corrected_charge_try", "").strip()
        if correct_amount:
            if re.fullmatch(r"\d+\.\d{2}", correct_amount):
                correct_amount = correct_amount.replace(".", ",")
            corrected, _ = parse_try(correct_amount)
        else:
            corrected, _ = parse_try(row["charged_amount_try_candidate"])
        if decision != "exclude" and (corrected is None or corrected <= 0):
            counts["invalid_manual_amounts"] += 1
            continue
        row["manual_decision"] = decision
        row["validation_status"] = "manually_resolved"
        row["include_in_purchase_rows_provisional"] = "1" if decision in ("keep", "installment") else "0"
        row["analysis_signed_amount_try"] = (
            "" if decision == "exclude" else
            f"{-corrected:.2f}" if decision == "credit" else f"{corrected:.2f}"
        )
        override = review.get("canonical_merchant_override", "").strip()
        if override:
            row["merchant_canonical"] = override
        review.update({k: row[k] for k in (
            "manual_decision", "validation_status", "include_in_purchase_rows_provisional",
            "analysis_signed_amount_try", "merchant_canonical")})
        counts["manually_resolved_rows"] += 1

    merchant_path = target / "merchant_aliases_PRIVATE.csv"
    if not merchant_path.exists():
        alias_rows = [{"merchant_key": key, "canonical_merchant": key,
                       "raw_example": merchant_example[key], "row_count": str(n)}
                      for key, n in merchant_counts.most_common() if key]
        write_csv(merchant_path, alias_rows,
                  ["merchant_key", "canonical_merchant", "raw_example", "row_count"])

    normalized_csv = target / "transactions_normalized_PRIVATE.csv"
    write_csv(normalized_csv, rows, list(dict.fromkeys(input_fields + FIELDS_ADDED)))
    review_cols = list(dict.fromkeys(input_fields + FIELDS_ADDED +
                ["decision", "corrected_charge_try", "canonical_merchant_override", "review_notes"]))
    write_csv(review_path, manual_review, review_cols)

    # Deterministic sample for comparing CSV extraction to original statement PDFs.
    # Includes straightforward cases and 2-money-token partner records.
    rng = random.Random(210)
    clean = [r for r in rows if r["validation_status"] == "provisional_purchase"]
    bonus_like = [r for r in clean if r.get("money_tokens") == "2"]
    single_money = [r for r in clean if r.get("money_tokens") == "1"]
    sample = rng.sample(single_money, min(10, len(single_money))) + \
             rng.sample(bonus_like, min(10, len(bonus_like)))
    sample_path = target / "pdf_spotcheck_PRIVATE.csv"
    sample_rows = []
    for r in sample:
        out = dict(r)
        out.update({"matches_original_pdf": "", "correct_amount_try": "", "notes": ""})
        sample_rows.append(out)
    write_csv(sample_path, sample_rows, list(dict.fromkeys(input_fields + FIELDS_ADDED +
                         ["matches_original_pdf", "correct_amount_try", "notes"])))

    summary = {
        "scope": "provisional structural audit, not fully verified financial ledger",
        "source_csv_sha256": hashlib.sha256(args.input_csv.read_bytes()).hexdigest(),
        "rows": len(rows), "valid_distinct_dates": len(valid_dates),
        "first_month": min(months, default=None), "last_month": max(months, default=None),
        "monthly_rows": dict(sorted(months.items())),
        "unique_strict_merchant_keys": len(merchant_counts),
        "count_metrics": dict(sorted(counts.items())),
        "manual_review_rows": len(manual_review),
        "manual_review_remaining": len(manual_review) - counts["manually_resolved_rows"],
        "spotcheck_rows": len(sample_rows),
        "limitations": [
            "Rightmost monetary token is provisional; compare samples to the PDF.",
            "A trailing plus after a non-payment amount indicates possible credit, not a proven refund.",
            "Monthly installment charges are not independent original purchases.",
            "Duplicate-looking same-day charges are retained pending manual checks.",
            "Merchant normalization removes accents/punctuation only; aliases need human approval.",
            "No spending totals are calculated until review decisions and spot checks are completed.",
        ],
    }
    summary_path = target / "audit_summary_private.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("DSA210 BANK VALIDATION V3 — structural checks only; no private data printed")
    print("Source rows:", len(rows))
    print("Provisional purchase rows:", counts["status_provisional_purchase"])
    print("Payment rows excluded:", counts["status_excluded_payment"])
    print("Rows initially requiring review:", len(manual_review))
    print("Manual decisions applied:", counts["manually_resolved_rows"])
    print("Manual review remaining:", len(manual_review) - counts["manually_resolved_rows"])
    print("  Possible credits (non-payment):", counts["kind_possible_credit"])
    print("  Installment charges:", counts["kind_installment_charge"])
    print("  Installment arithmetic consistent:", counts["installment_arithmetic_ok"])
    print("  Possible duplicate groups:", counts["possible_duplicate_groups"])
    print("  Rows in possible duplicate groups:", counts["rows_in_possible_duplicate_groups"])
    print("  Invalid amount/date rows:", counts["invalid_amount_rows"], "/", counts["invalid_date_rows"])
    print("Unique strict merchant labels:", len(merchant_counts))
    print("Two-money-token purchase candidates (before review):", counts["two_money_token_purchase_rows"])
    print("PRIVATE outputs saved in:", target)
    for name in (normalized_csv.name, review_path.name, merchant_path.name, sample_path.name, summary_path.name):
        print(" -", name)
    print("NEXT: check manual_review_PRIVATE.csv and pdf_spotcheck_PRIVATE.csv against originals.")
    print("To apply edited 'decision' cells, save manual_review_PRIVATE.csv and rerun this script.")
    print("Decisions: keep / installment / credit / exclude. Do not guess if uncertain.")
    print("Do NOT upload private CSVs to GitHub. No spending totals have been calculated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

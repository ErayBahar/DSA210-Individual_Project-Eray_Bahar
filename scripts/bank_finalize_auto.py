#!/usr/bin/env python3
"""DSA210 — privacy-preserving, zero-manual-review bank-statement finalizer.

Input: CSV emitted by bank_pdf_extract_v2.py, optionally accompanied by the
original statement PDFs. No data leaves your computer. Never commit private
output CSVs, PDFs, or the input CSV to a public repository.

Principle: automatically classify when rules are defensible, and retain
uncertainty instead of inventing corrections or deduplicating real purchases.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

MONEY = re.compile(r"(?<!\d)(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}[+-]?(?!\d)")
INST = re.compile(r"(?P<unit>(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})\s*[xX×]\s*"
                  r"(?P<count>\d+)\s*=\s*(?P<total>(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})")
INST_NO = re.compile(r"\b(\d+)\s*\.\s*taksit\b", re.I)
REFUND_TERMS = ("iade", "iptal", "refund", "chargeback", "ters islem")
FEE_TERMS = ("faiz", "kart aidat", "uyelik ucreti", "gecikme ucreti", "nakit avans")
PAYMENT_TERMS = ("odemeniz icin tesekkur", "odeme alindi", "odeme icin tesekkur")
REQUIRED = {"statement_index", "page", "row_number", "date", "transaction_type",
            "merchant_or_description", "charged_amount_try_candidate", "source_line_private"}
OUT_FIELDS = ["row_id", "date", "year_month", "statement_index", "page", "merchant_raw",
              "merchant_normalized", "section", "amount_try", "cashflow_try",
              "kind", "installment_index", "installment_count", "original_total_try",
              "confidence", "analysis_tier", "flags", "pdf_verified", "duplicate_group"]


def fold(s: str) -> str:
    s = s.replace("İ", "I").replace("ı", "i")
    return "".join(ch for ch in unicodedata.normalize("NFKD", s.casefold())
                   if not unicodedata.combining(ch))


def merchant_key(s: str) -> str:
    # Avoid joining businesses with merely similar names or different branches.
    s = re.sub(r"[^a-z0-9]+", " ", fold(s))
    return " ".join(s.upper().split())


def to_money(s: str) -> tuple[Decimal | None, str]:
    s = s.strip()
    if MONEY.fullmatch(s) is None:
        return None, "?"
    suffix = s[-1] if s[-1] in "+-" else ""
    body = s[:-1] if suffix else s
    try:
        amount = Decimal(body.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None, "?"
    return amount, suffix


def fmt(v: Decimal | None) -> str:
    return "" if v is None else f"{v:.2f}"


def protect_excel(s: str) -> str:
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def csv_write(path: Path, data: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in data:
            writer.writerow({field: protect_excel(str(row.get(field, ""))) for field in fields})


def pdf_line_inventory(pdf_folder: Path) -> tuple[dict[tuple[int,int,str], int], int]:
    try:
        import pdfplumber
    except ImportError:
        raise RuntimeError("Install pdfplumber with: py -m pip install pdfplumber")
    pdfs = sorted(pdf_folder.rglob("*.pdf"))
    if not pdfs:
        raise RuntimeError("No PDFs were found in the supplied --pdf-folder")
    inventory = Counter()
    for doc_index, pdf in enumerate(pdfs, start=1):
        with pdfplumber.open(pdf) as reader:
            for page_index, page in enumerate(reader.pages, start=1):
                txt = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
                inventory.update((doc_index, page_index, line.strip()) for line in txt.splitlines() if line.strip())
    return inventory, len(pdfs)


def main() -> int:
    ap = argparse.ArgumentParser(description="Automatic conservative finalization of bank PDF extraction")
    ap.add_argument("input_csv", type=Path, help="transactions_private_REVIEW.csv produced by V2")
    ap.add_argument("--pdf-folder", type=Path, default=None, help="Original statements folder for automatic source verification")
    ap.add_argument("--out", type=Path, default=None, help="Private output folder")
    args = ap.parse_args()
    if not args.input_csv.is_file():
        ap.error(f"CSV not found: {args.input_csv}")
    with args.input_csv.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            ap.error("Required columns missing: " + ", ".join(sorted(missing)))
        input_rows = list(reader)
    if not input_rows:
        ap.error("Input CSV is empty")
    output = args.out or args.input_csv.parent / "auto_final_private"
    output.mkdir(parents=True, exist_ok=True)

    pdf_inventory = None
    pdf_count = 0
    if args.pdf_folder is not None:
        if not args.pdf_folder.is_dir():
            ap.error(f"PDF folder not found: {args.pdf_folder}")
        try:
            pdf_inventory, pdf_count = pdf_line_inventory(args.pdf_folder)
        except Exception as ex:
            ap.error(str(ex))
    pdf_consumed: Counter = Counter()
    rows: list[dict] = []
    ids = Counter()

    for input_row in input_rows:
        index = (input_row.get("statement_index", "").strip(), input_row.get("page", "").strip(),
                 input_row.get("source_line_private", "").strip())
        try:
            sid, page = int(index[0]), int(index[1])
        except (ValueError, TypeError):
            sid, page = -1, -1
        identifier = f"S{input_row.get('statement_index')}_P{input_row.get('page')}_R{input_row.get('row_number')}"
        ids[identifier] += 1
        raw = input_row["source_line_private"].strip()
        tokens = MONEY.findall(raw)
        raw_amount = input_row["charged_amount_try_candidate"].strip()
        amount, suffix = to_money(raw_amount)
        flags = set()
        try:
            d = date.fromisoformat(input_row["date"])
            day = d.isoformat()
            month = day[:7]
        except ValueError:
            flags.add("invalid_date")
            day, month = "", ""
        if amount is None or amount <= 0:
            flags.add("invalid_amount")
        if not tokens or tokens[-1] != raw_amount:
            flags.add("candidate_amount_not_rightmost")
        if input_row.get("money_tokens", "").isdigit() and int(input_row["money_tokens"]) != len(tokens):
            flags.add("money_token_count_mismatch")

        pdf_state = "not_checked"
        if pdf_inventory is not None:
            key = (sid, page, raw)
            pdf_consumed[key] += 1
            pdf_state = "matched" if pdf_consumed[key] <= pdf_inventory.get(key, 0) else "unmatched"
            if pdf_state != "matched":
                flags.add("not_matched_to_pdf")
        kind = input_row.get("transaction_type", "").strip()
        normalized_source = fold(raw)
        if kind == "payment_exclude" or any(t in normalized_source for t in PAYMENT_TERMS):
            kind = "card_repayment"
        elif suffix == "+" or kind == "refund_review" or any(t in normalized_source for t in REFUND_TERMS):
            kind = "probable_credit"
        elif kind == "installment_review" or "taksit" in normalized_source:
            kind = "installment_charge"
        elif kind == "fee_review" or any(t in normalized_source for t in FEE_TERMS):
            kind = "fee_or_interest"
        elif kind == "purchase_candidate":
            kind = "purchase"
        else:
            kind = "unknown"
            flags.add("unknown_kind")

        inst_idx, inst_count, original_total = "", "", ""
        if kind == "installment_charge":
            parts = INST.search(raw)
            nth = INST_NO.search(normalized_source)
            if not parts or not nth or amount is None:
                flags.add("incomplete_installment_details")
            else:
                unit, _ = to_money(parts.group("unit"))
                total, _ = to_money(parts.group("total"))
                n, k = int(parts.group("count")), int(nth.group(1))
                inst_idx, inst_count = str(k), str(n)
                original_total = fmt(total)
                if not (unit is not None and total is not None and 1 <= k <= n <= 60
                        and abs(unit * n - total) <= Decimal("0.06")
                        and abs(unit - amount) <= Decimal("0.02")):
                    flags.add("installment_arithmetic_problem")

        merchant = input_row["merchant_or_description"].strip()
        mkey = merchant_key(merchant)
        if not mkey:
            flags.add("missing_merchant")
        if kind == "purchase" and len(tokens) > 2:
            flags.add("unusual_money_tokens")

        # Payments are not expenditures. Credits are reversals (negative cashflow)
        # but their meaning cannot be proven from signs alone.
        signed = -amount if kind == "probable_credit" and amount is not None else amount
        if kind in {"card_repayment", "fee_or_interest", "unknown"}:
            signed = None
        row = {
            "row_id": identifier, "date": day, "year_month": month,
            "statement_index": input_row.get("statement_index", ""),
            "page": input_row.get("page", ""),
            "merchant_raw": merchant, "merchant_normalized": mkey,
            "section": input_row.get("statement_section", ""),
            "amount_try": fmt(amount), "cashflow_try": fmt(signed),
            "kind": kind, "installment_index": inst_idx,
            "installment_count": inst_count, "original_total_try": original_total,
            "confidence": "", "analysis_tier": "", "flags": "", "pdf_verified": pdf_state,
            "duplicate_group": "", "_flags": flags,
            "_amount": amount, "_signed": signed,
        }
        rows.append(row)

    dup_map = defaultdict(list)
    for r in rows:
        if r["date"] and r["merchant_normalized"] and r["_amount"] is not None and r["kind"] != "card_repayment":
            dup_map[(r["date"], r["merchant_normalized"], r["amount_try"])].append(r)
    dup_groups = 0
    for group in dup_map.values():
        if len(group) > 1:
            dup_groups += 1
            for r in group:
                r["duplicate_group"] = f"D{dup_groups:03d}"
                r["_flags"].add("possible_duplicate_not_removed")

    hard_flags = {"invalid_date", "invalid_amount", "candidate_amount_not_rightmost",
                  "money_token_count_mismatch", "not_matched_to_pdf", "missing_merchant",
                  "unusual_money_tokens", "unknown_kind", "incomplete_installment_details",
                  "installment_arithmetic_problem"}
    for r in rows:
        flags = set(r["_flags"])
        if ids[r["row_id"]] > 1:
            flags.add("duplicate_source_row_id")
        r["flags"] = ";".join(sorted(flags))
        if r["kind"] == "card_repayment":
            r["confidence"] = "high" if not (flags & hard_flags) else "low"
            r["analysis_tier"] = "excluded_repayment"
        elif r["kind"] in {"fee_or_interest", "unknown"} or flags & (hard_flags | {"duplicate_source_row_id"}):
            r["confidence"] = "low"
            r["analysis_tier"] = "excluded_uncertain"
        elif r["kind"] == "probable_credit":
            r["confidence"] = "medium"
            r["analysis_tier"] = "inclusive_only"
        elif "possible_duplicate_not_removed" in flags:
            r["confidence"] = "medium"
            r["analysis_tier"] = "inclusive_only"
        else:
            r["confidence"] = "high" if pdf_inventory is not None else "medium"
            r["analysis_tier"] = "strict_and_inclusive"

    full = list(rows)
    strict = [r for r in rows if r["analysis_tier"] == "strict_and_inclusive"]
    inclusive = [r for r in rows if r["analysis_tier"] in {"strict_and_inclusive", "inclusive_only"}]
    uncertain = [r for r in rows if r["analysis_tier"] in {"inclusive_only", "excluded_uncertain"}]
    for file, part in [
        ("transactions_all_classified_PRIVATE.csv", full),
        ("transactions_strict_PRIVATE.csv", strict),
        ("transactions_inclusive_PRIVATE.csv", inclusive),
        ("transactions_uncertain_PRIVATE.csv", uncertain),
    ]:
        csv_write(output / file, part, OUT_FIELDS)

    by_month = defaultdict(lambda: {"strict_count": 0, "inclusive_count": 0,
                                 "strict_sum": Decimal("0"), "inclusive_sum": Decimal("0"),
                                 "uncertain_count": 0})
    for r in rows:
        if not r["year_month"]:
            continue
        agg = by_month[r["year_month"]]
        if r["analysis_tier"] == "strict_and_inclusive":
            agg["strict_count"] += 1
            if r["_signed"] is not None:
                agg["strict_sum"] += r["_signed"]
        if r["analysis_tier"] in {"strict_and_inclusive", "inclusive_only"}:
            agg["inclusive_count"] += 1
            if r["_signed"] is not None:
                agg["inclusive_sum"] += r["_signed"]
        if r["analysis_tier"] == "inclusive_only":
            agg["uncertain_count"] += 1
    monthly = [dict(month=month, strict_charge_rows=a["strict_count"],
                    inclusive_rows=a["inclusive_count"],
                    inclusive_only_rows=a["uncertain_count"],
                    strict_charge_total_try=fmt(a["strict_sum"]),
                    inclusive_net_total_try=fmt(a["inclusive_sum"]))
               for month, a in sorted(by_month.items())]
    csv_write(output / "monthly_comparison_PRIVATE.csv", monthly,
              ["month", "strict_charge_rows", "inclusive_rows", "inclusive_only_rows",
               "strict_charge_total_try", "inclusive_net_total_try"])

    counts = Counter(r["analysis_tier"] for r in rows)
    kinds = Counter(r["kind"] for r in rows)
    flags_count = Counter(f for r in rows for f in r["_flags"])
    summary = {
        "scope": "Automated provisional ledger with explicit uncertainty; not an audited bank balance",
        "input_sha256": hashlib.sha256(args.input_csv.read_bytes()).hexdigest(),
        "pdf_verification_enabled": pdf_inventory is not None,
        "pdf_count": pdf_count,
        "records_total": len(rows),
        "kind_counts": dict(sorted(kinds.items())),
        "tier_counts": dict(sorted(counts.items())),
        "possible_duplicate_groups": dup_groups,
        "flag_counts": dict(sorted(flags_count.items())),
        "strict_analysis_rows": len(strict),
        "inclusive_analysis_rows": len(inclusive),
        "uncertain_rows": len(uncertain),
        "normalized_merchant_labels": len({r["merchant_normalized"] for r in rows if r["merchant_normalized"]}),
        "months": len(by_month),
        "limitations": [
            "Automatic PDF text matching cannot prove visual column accuracy.",
            "Same-day identical charges are kept only in the inclusive scenario.",
            "Non-payment trailing '+' values are treated as probable credits, only in the inclusive scenario.",
            "Installment amounts are statement-period charges, not the original full purchase prices.",
            "Merchant normalization does not merge branches or payment processors without sufficient evidence.",
            "Statements reflect credit-card activity only, not all personal consumption.",
        ],
    }
    (output / "auto_validation_summary_PRIVATE.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    public_summary = {"total_rows": len(rows), "strict_rows": len(strict), "inclusive_rows": len(inclusive),
                      "uncertain_rows": len(uncertain), "pdf_verification_enabled": pdf_inventory is not None,
                      "pdf_count": pdf_count, "months": len(by_month)}
    (output / "aggregate_audit_summary_SHAREABLE.json").write_text(
        json.dumps(public_summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("DSA210 BANK AUTOMATIC FINALIZER — no manual decisions or private values printed")
    print("PDF-source verification:", "enabled" if pdf_inventory is not None else "not requested", "| PDFs:", pdf_count)
    print("Total rows:", len(rows))
    print("Transaction classes:", ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
    print("Strict analysis rows:", len(strict))
    print("Inclusive analysis rows:", len(inclusive))
    print("Uncertain rows:", len(uncertain))
    print("Potential duplicate groups (NOT deleted):", dup_groups)
    print("Files written to private directory:", output)
    print("Only aggregate_audit_summary_SHAREABLE.json is intended for optional sharing.")
    print("No individual transaction values, names, or raw PDFs should go to GitHub.")
    return 0

if __name__ == "__main__":
    sys.exit(main())

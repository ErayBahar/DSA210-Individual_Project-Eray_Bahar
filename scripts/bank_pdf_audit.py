#!/usr/bin/env python3
"""Audit text-based Turkish credit-card PDFs locally without revealing transactions.

This is deliberately a *candidate row* audit, not a financial ledger parser.
No raw text, merchant names, account details or transaction-level files are emitted.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from pathlib import Path
import re
import sys
import unicodedata

try:
    import pdfplumber
except ImportError:
    sys.exit("Missing package. Run: py -m pip install pdfplumber")

MONTHS = {
    "ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5,
    "haziran": 6, "temmuz": 7, "agustos": 8, "eylul": 9,
    "ekim": 10, "kasim": 11, "aralik": 12,
}
DATE_ROW = re.compile(r"^\s*(\d{1,2})\s+([\wÇĞİÖŞÜçğıöşü]+)\s+(20\d{2})\b\s*(.*)$", re.UNICODE)
MONEY = re.compile(r"(?<!\d)(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}(?:[+-])?(?!\d)")
PAYMENT_WORDS = ("odemeniz icin tesekkur", "odeme icin tesekkur", "odeme alindi")
REFUND_WORDS = ("iade", "iptal", "refund", "chargeback", "ters islem")
CHARGE_WORDS = ("faiz", "vergi", "kart aidat", "uyelik ucreti", "nakit avans", "gecikme ucreti")


def ascii_tr(text: str) -> str:
    # Casefold and transliterate Turkish-specific I to preserve consistent matching.
    text = text.replace("İ", "I").replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def classify(row_text: str) -> str:
    normalized = ascii_tr(row_text)
    if any(k in normalized for k in PAYMENT_WORDS):
        return "payment (exclude from purchases)"
    if any(k in normalized for k in REFUND_WORDS):
        return "refund/cancellation (review)"
    if any(k in normalized for k in CHARGE_WORDS):
        return "fees/interest (review)"
    if "taksit" in normalized:
        return "installment row (review)"
    return "purchase candidate"


def parse_date_line(text: str):
    match = DATE_ROW.match(text)
    if not match:
        return None
    day, month_name, year, rest = match.groups()
    month = MONTHS.get(ascii_tr(month_name))
    if month is None:
        return None
    try:
        dt = date(int(year), month, int(day))
    except ValueError:
        return None
    return dt, rest


def audit_pdf(path: Path):
    result = {
        "pages": 0, "pages_with_text": 0,
        "dated_rows": 0, "amount_candidates": 0, "dated_without_amount": 0,
        "kinds": Counter(), "months": Counter(), "date_min": None, "date_max": None,
        "possible_multi_amount": 0, "transaction_section_present": False,
    }
    with pdfplumber.open(path) as pdf:
        result["pages"] = len(pdf.pages)
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
            if not text.strip():
                continue
            result["pages_with_text"] += 1
            if "donem ici islemler" in ascii_tr(text):
                result["transaction_section_present"] = True
            for line in text.splitlines():
                parsed = parse_date_line(line)
                if parsed is None:
                    continue
                dt, rest = parsed
                result["dated_rows"] += 1
                amounts = MONEY.findall(rest)
                if not amounts:
                    result["dated_without_amount"] += 1
                    continue
                result["amount_candidates"] += 1
                if len(amounts) > 1:
                    result["possible_multi_amount"] += 1
                result["kinds"][classify(rest)] += 1
                result["months"][dt.strftime("%Y-%m")] += 1
                if result["date_min"] is None or dt < result["date_min"]:
                    result["date_min"] = dt
                if result["date_max"] is None or dt > result["date_max"]:
                    result["date_max"] = dt
    return result


def main():
    parser = argparse.ArgumentParser(description="Local aggregate-only audit of Turkish transaction PDFs")
    parser.add_argument("folder", type=Path, help="Directory containing one or more statement PDFs")
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error("Folder not found: " + str(args.folder))
    paths = sorted(args.folder.rglob("*.pdf"))
    print("BANK PDF AUDIT — aggregate counts only; no merchant names, descriptions, or amounts")
    print("PDFs found:", len(paths))
    if not paths:
        print("No PDFs found. Put your statement PDFs in the specified folder.")
        return
    summary = Counter()
    kinds = Counter()
    months = Counter()
    bounds = []
    for idx, path in enumerate(paths, 1):
        try:
            a = audit_pdf(path)
        except Exception as exc:
            print(f"Statement #{idx}: Could not read ({type(exc).__name__}).")
            summary["unreadable_pdfs"] += 1
            continue
        summary["pages"] += a["pages"]
        summary["pages_with_text"] += a["pages_with_text"]
        summary["dated_rows"] += a["dated_rows"]
        summary["amount_candidates"] += a["amount_candidates"]
        summary["dated_without_amount"] += a["dated_without_amount"]
        summary["possible_multi_amount"] += a["possible_multi_amount"]
        summary["with_section_header"] += int(a["transaction_section_present"])
        kinds.update(a["kinds"])
        months.update(a["months"])
        if a["date_min"]:
            bounds.extend([a["date_min"], a["date_max"]])
        print(f"Statement #{idx}: {a['pages']} pages, {a['pages_with_text']} pages with text, "
              f"{a['amount_candidates']} dated rows with monetary-looking text, "
              f"{a['dated_without_amount']} dated rows without detected amount")
    print("\nOVERALL")
    print("Pages with extractable text:", summary["pages_with_text"], "/", summary["pages"])
    print("Transaction-like dated rows with an amount:", summary["amount_candidates"])
    print("Dated rows lacking a recognized amount:", summary["dated_without_amount"])
    print("Rows with multiple monetary numbers (installments/points possible):", summary["possible_multi_amount"])
    print("Files where 'period transactions' heading was found:", summary["with_section_header"])
    print("Earliest/latest dated candidate:", f"{min(bounds)} / {max(bounds)}" if bounds else "none")
    print("Candidate row types (approximate):")
    for kind, count in kinds.most_common():
        print(f"  {kind}: {count}")
    print("Candidate rows by calendar month (NOT billing-month totals):")
    for month, count in sorted(months.items()):
        print(f"  {month}: {count}")
    print("\nIMPORTANT: counts are provisional. Payments, installments, refunds, bonus points, "
          "wrapped PDF rows and overlapping statements require validation before spending analysis.")
    print("No data was exported or uploaded by this script.")


if __name__ == "__main__":
    main()

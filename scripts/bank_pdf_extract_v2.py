#!/usr/bin/env python3
"""Local first-pass ledger extraction from text-based Turkish credit-card PDFs.

Creates PRIVATE transaction-level CSVs in the chosen output folder. Do not upload
those files to a public GitHub repository. No merchant names/amounts are printed.
This is intentionally a staging extractor: all amounts and categorization require
human validation before computing spending totals.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import re
import sys
import unicodedata

try:
    import pdfplumber
except ImportError:
    sys.exit("Missing pdfplumber. Run: py -m pip install pdfplumber")

MONTHS = {"ocak": 1, "subat": 2, "mart": 3, "nisan": 4,
          "mayis": 5, "haziran": 6, "temmuz": 7, "agustos": 8,
          "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12}
DATE = re.compile(r"^\s*(\d{1,2})\s+([\wÇĞİÖŞÜçğıöşü]+)\s+(20\d{2})\b\s*(.*)$", re.UNICODE)
AMOUNT = re.compile(r"(?<!\d)(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}[+-]?(?!\d)")
STOP_HEADERS = ("ozet", "hesap ozeti", "odeme bilgileri", "kart bilgileriniz")
PAYMENTS = ("odemeniz icin tesekkur", "odeme alindi", "odeme icin tesekkur")
REFUNDS = ("iade", "iptal", "refund", "chargeback", "ters islem")
FEES = ("faiz", "kart aidat", "uyelik ucreti", "gecikme ucreti", "nakit avans")
FIELDS = ["statement_index", "page", "row_number", "date", "year_month",
          "transaction_type", "statement_section", "merchant_or_description",
          "charged_amount_try_candidate", "money_tokens", "review_required",
          "possible_duplicate", "source_line_private"]


def fold(s):
    s = s.replace("İ", "I").replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold())
                   if not unicodedata.combining(c))


def row_date(text):
    match = DATE.match(text)
    if not match:
        return None
    day, mo, year, rest = match.groups()
    mo = MONTHS.get(fold(mo))
    if mo is None:
        return None
    try:
        return date(int(year), mo, int(day)), rest
    except ValueError:
        return None


def classify(rest):
    low = fold(rest)
    if any(x in low for x in PAYMENTS):
        return "payment_exclude"
    if any(x in low for x in REFUNDS):
        return "refund_review"
    if any(x in low for x in FEES):
        return "fee_review"
    if "taksit" in low or re.search(r"\d[,\d.]+\s*x\s*\d+\s*=", low):
        return "installment_review"
    return "purchase_candidate"


def extract_rows(pdf_paths):
    result = []
    pages = 0
    for pdf_number, path in enumerate(pdf_paths, start=1):
        in_transactions = False
        section = "unspecified"
        with pdfplumber.open(path) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                pages += 1
                page_text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
                for line in page_text.splitlines():
                    clean = line.strip()
                    low = fold(clean)
                    if "donem ici islemler" in low:
                        in_transactions = True
                    if "bonus program ortaklari disi" in low:
                        section = "nonpartner"
                    elif "bonus program ortaklari'nda" in low or "bonus program ortaklarinda" in low:
                        section = "partner"
                    parsed = row_date(clean)
                    if not parsed or not in_transactions:
                        continue
                    dt, rest = parsed
                    values = list(AMOUNT.finditer(rest))
                    if not values:
                        continue
                    # Credit statements sometimes include reward points and installment totals;
                    # the visually rightmost monetary token is only a CANDIDATE card charge.
                    charge = values[-1].group()
                    merchant = rest[:values[0].start()].strip(" -:")
                    kind = classify(rest)
                    review = (kind != "purchase_candidate" or len(values) > 1
                              or not merchant or charge.endswith("+"))
                    result.append({
                        "statement_index": pdf_number, "page": page_num,
                        "row_number": len(result)+1, "date": dt.isoformat(),
                        "year_month": dt.strftime("%Y-%m"), "transaction_type": kind,
                        "statement_section": section,
                        "merchant_or_description": merchant,
                        "charged_amount_try_candidate": charge,
                        "money_tokens": len(values), "review_required": int(review),
                        "possible_duplicate": 0, "source_line_private": clean,
                    })
    return result, pages


def write_csv(path, rows):
    # utf-8-sig makes Turkish text readable when opened in Microsoft Excel.
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description="Local first-pass ledger extraction; private CSV output")
    ap.add_argument("pdf_folder", type=Path)
    ap.add_argument("--out", type=Path, default=None,
                    help="Local private output directory (default: PDF_FOLDER/_audit_private)")
    args = ap.parse_args()
    if not args.pdf_folder.is_dir():
        ap.error("PDF directory does not exist")
    pdf_paths = sorted(args.pdf_folder.rglob("*.pdf"))
    if not pdf_paths:
        ap.error("No PDFs found")
    rows, pages = extract_rows(pdf_paths)
    seen = defaultdict(list)
    for r in rows:
        # Keep these rows: identical purchases can be legitimate, as can overlapping statements.
        key = (r["date"], fold(r["merchant_or_description"]), r["charged_amount_try_candidate"])
        seen[key].append(r)
    for group in seen.values():
        if len(group) > 1:
            for r in group:
                r["possible_duplicate"] = 1
                r["review_required"] = 1
    target = args.out or args.pdf_folder / "_audit_private"
    target.mkdir(parents=True, exist_ok=True)
    private = target / "transactions_private_REVIEW.csv"
    review = target / "flagged_rows_private.csv"
    write_csv(private, rows)
    flagged = [r for r in rows if r["review_required"]]
    write_csv(review, flagged)

    kinds = Counter(r["transaction_type"] for r in rows)
    months = Counter(r["year_month"] for r in rows)
    unique_merchants = len({fold(r["merchant_or_description"]) for r in rows
                            if r["transaction_type"] in ("purchase_candidate", "installment_review")
                            and r["merchant_or_description"]})
    print("LOCAL BANK DATA EXTRACTION — private files generated; no transaction text printed")
    print("PDF files:", len(pdf_paths), "| Pages:", pages)
    print("Extracted dated rows:", len(rows))
    for kind, count in kinds.most_common():
        print(" ", kind + ":", count)
    print("Unique merchant/description strings (not normalized by business):", unique_merchants)
    print("Rows with review flags:", len(flagged))
    print("Rows with possible duplicate flags:", sum(r["possible_duplicate"] for r in rows))
    print("Monthly row counts:")
    for mo, count in sorted(months.items()):
        print(" ", mo, count)
    print("PRIVATE CSV created:", private)
    print("PRIVATE REVIEW CSV created:", review)
    print("WARNING: Do not upload either CSV to GitHub or share them unredacted.")
    print("No financial totals are computed until candidate amounts and exclusions are verified.")


if __name__ == "__main__":
    main()

# Local preprocessing scripts

These scripts were run locally during the December 2026 audit. All real input files and transaction-level outputs remain private. The scripts contain no personal search terms, merchants, account numbers or dataset rows.

## Google Takeout

For an extracted Takeout folder containing Google My Activity and YouTube histories:

```powershell
py scripts/google_takeout_audit.py "C:\Takeout\Takeout"
py scripts/google_takeout_audit_v2.py "C:\Takeout\Takeout"
py scripts/google_takeout_audit_v3.py "C:\Takeout\Takeout"
```

V1 counts dated activity entries, V2 checks record repetition and monthly activity, and V3 adds feature availability and overlapping video identifiers. Parsing is tailored to the exported HTML layout and may require adjustment for other accounts or locales.

## Bank statements

With original PDF statements in `C:\BankStatements`:

```powershell
py -m pip install -r requirements.txt
py scripts/bank_pdf_audit.py "C:\BankStatements"
py scripts/bank_pdf_extract_v2.py "C:\BankStatements"
py scripts/bank_validate_v3.py "C:\BankStatements\_audit_private\transactions_private_REVIEW.csv"
py scripts/bank_finalize_auto.py "C:\BankStatements\_audit_private\transactions_private_REVIEW.csv" --pdf-folder "C:\BankStatements"
```

**Important:** Transaction-level CSVs, PDF text, per-merchant outputs and amounts are private. Bank classifications and duplicate detection are provisional. The finalizer produces strict and inclusive private selections and an aggregate-only summary. Do not publish private output files.

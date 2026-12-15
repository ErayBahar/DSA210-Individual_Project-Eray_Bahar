# Audit methods, caveats and reproducibility

## Google activity

The local HTML audits parse activity blocks and timestamp text, locate linked content and recognizable search parameters / video identifiers, and aggregate counts by day and month. The analysis does **not** publish any search query, URL, video title, account identifier, or personal content.

- HTML labels are assumed to provide the event date; their correctness has not been independently established.
- Search-query parameters imply potential text features, **not yet validated topic classifications**.
- YouTube My Activity and dedicated watch/search files overlap. Shared video IDs, even on the same day, are insufficient to deduplicate exact play events.
- Viewing events are not watch duration. No psychological state, interest level, or engagement quality can be inferred from event count alone.
- Missing historical months could reflect account retention, deleted history, or changing device settings.
- Counts of repeated video IDs are not a count of repeated viewing sessions with a verified duration.

## Bank statements

Eleven text-readable PDFs were scanned locally using `pdfplumber`. Scripts extracted dated statement lines and candidate rightmost monetary values, classified payments, installments and likely credits, and retained ambiguous duplicate-looking charges for sensitivity analysis.

- Payments of card balances are not new purchases.
- Installment rows describe statement-period charges, not an additional full-price transaction.
- Same merchant/date/amount can reflect genuine separate transactions; such rows should not automatically be removed.
- A refund-like suffix or description signals a *probable* credit, not a verified classification.
- The strict and inclusive variants serve as sensitivity analyses; automated string matching to PDF text cannot confirm full financial accuracy.
- The data may cover only one card and need not capture all personal expenditures.

## Interpretation

This is a **single-person longitudinal case study**. Many events do not imply many independent people. Candidate questions remain exploratory until the final data source and units of analysis are defined. Any later hypothesis testing should state assumptions, control relevant temporal confounders, quantify uncertainty, and avoid causal claims without an adequate design.

## Safe publishing

All raw account archives, individual-level financial rows, search text, and identifying histories are excluded. They must never be added to Git, even temporarily, as Git can retain them in history. Public examples should be synthetic or carefully aggregated. See `data/README.md`.

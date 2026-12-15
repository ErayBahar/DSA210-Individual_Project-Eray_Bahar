# Data acquisition milestone — 15 December 2026

The following figures are **aggregate outputs from local audit scripts**, not independently verified behavioral conclusions. This milestone documents historical data acquisition and quality assessment. All raw histories and bank statements remain local.

## Google Takeout

Google Takeout contained eight categories, including My Activity, YouTube, Chrome, Google Fit, Maps, Tasks, and Timeline. The Timeline folder contained only `Settings.json`; historical location visits were not available in that export.

| Dataset | All dated events | Events June 2025–Nov 2026 | Active dates in window |
| --- | ---: | ---: | ---: |
| Google Search (My Activity) | 27,924 | 27,464 | 522 |
| YouTube My Activity | 28,787 | 26,278 | 533 |
| YouTube dedicated watch history | 23,546 | 23,378 | 528 |
| YouTube search history | 2,238 | 2,219 | 467 |

Additional feature availability (all dates):

- Google Search: 15,393 records with a recognizable Google search query parameter in a link. This does not establish that every event is a user-entered search or that every title can be analyzed accurately.
- Dedicated YouTube watch history: 23,530 records with recognizable video IDs; 17,524 distinct video IDs; 2,619 IDs appeared more than once; 6,006 views beyond the first sighting of their respective IDs.
- YouTube My Activity: 25,668 records with recognizable video IDs; 19,417 distinct IDs.
- Between YouTube My Activity and watch history: 17,506 shared video IDs and 23,398 shared *(video ID, calendar date)* pairs. **These are not necessarily exact event duplicates**. Do not add source counts together.
- Days with both Google Search and YouTube watch activity in the primary window: **517** (Google-only: 5; YouTube-only: 11).

The primary window is 1 June 2025–30 November 2026. Sparse historical events outside this window and retention gaps make earlier years less suitable. December 2026 is incomplete.

## Bank statements

| Audit measure | Result |
| --- | ---: |
| Statement PDFs | 11 |
| Pages with extractable text | 34 / 34 |
| Dated transaction-like rows | 366 |
| Candidate date range | 2026-01-06 to 2026-11-29 |
| Distinct unnormalized merchant/description strings | 217 |
| Card repayments | 10 |
| Installment charges | 10 |
| Probable credits | 3 |
| Ordinary purchase-classified rows | 343 |
| Strict analysis rows | 340 |
| Inclusive analysis rows | 356 |
| Uncertain rows | 16 |
| Potential duplicate groups (not deleted) | 6 |

This is a **provisional automated classification**. The 340 strict rows are a conservative subset and the 356 inclusive rows preserve more ambiguous cases; no totals are claimed to reconcile to the bank's official ledger. Installment charges, bonuses, refunds, line wrapping, and repeated merchant charges make automated extraction imperfect.

## Pending exports

- Spotify extended streaming history — requested; awaiting arrival.
- Instagram account data — requested; awaiting arrival.
- TikTok account data — requested; awaiting arrival.

These sources will be inspected for actual record content, timestamps, overlap, and historical coverage to inform the statistical study design.

## Next milestone

1. Audit incoming Spotify, Instagram and TikTok exports.
2. Assess meaningful variables, missingness and cross-platform comparability.
3. Specify coherent research questions and defensible statistical comparisons supported by the available features.
4. Engineer final features, perform exploratory and inferential analyses, publish non-identifying results.

# DSA210 — Individual Data Science Project

**Student:** Eray Bahar  
**Course:** DSA210 — Introduction to Data Science  
**University:** Sabancı University  
**Academic Year:** 2026–2027

> **Milestone 01 (15 December 2026):** Personal data acquisition, cross-platform coverage audits, and automated data-quality assessment.

## Project approach

This project investigates historical patterns in **my own digital activity and consumption records**. It emphasizes original data integration, feature engineering, exploratory analysis, statistical hypothesis testing, sensitivity checks, and clear visual presentation rather than prediction models.

The first milestone establishes a reproducible evidence base: data coverage, usable fields, source overlap, and extraction uncertainty. The counts below are **data-quality diagnostics**, not claims about behavioral causes or effects.

## Milestone 01 — data inventory

| Source | Audited records | Current status |
| --- | ---: | --- |
| Google Search (My Activity) | 27,924 | Audited; primary window June 2025–November 2026 |
| YouTube watch history | 23,546 | Audited; 17,524 distinct video IDs across all dates |
| YouTube search history | 2,238 | Audited; historical search events present |
| YouTube My Activity | 28,787 | Overlapping events: **do not add to dedicated YouTube histories** |
| Credit-card statements | 366 transaction-like records | 11 PDFs; automated, provisional extraction |
| Spotify | — | Extended streaming history requested |
| Instagram | — | Export requested |
| TikTok | — | Export requested |

- **517 days** with both Google Search and YouTube watch activity (June 2025–November 2026).
- Bank data: **340 strict** rows, **356 inclusive** rows, and **16 uncertain** rows following an automated classification process.
- Google Maps Timeline's Takeout export contained only a settings file; location visit history was **not confirmed**.

See [detailed data inventory](audits/2026-12-15_data_inventory.md), [aggregate audit JSON](audits/aggregate_results.json), and [methodological limitations](audits/methods_and_limitations.md).

## Reproducible processing code

The scripts in [scripts/](scripts/) provide the local historical-data audit pipeline. They operate on personally obtained exports and write local diagnostics or private intermediate files. Commands and workflow are documented in [scripts/README.md](scripts/README.md).

**No personal activity histories, individual transactions, bank PDFs, or account exports are stored in this repository.** The inputs remain local and private. Public artifacts contain only scripts, aggregated counts, and methodological documentation.

## Progress

- [x] Submit permanent GitHub repository URL.
- [x] Acquire Google Takeout and historical card statements.
- [x] Audit Search and YouTube record counts, metadata, and overlap.
- [x] Extract bank transaction candidates and classify uncertainty automatically.
- [x] Document a privacy-safe GitHub milestone.
- [ ] Audit Spotify, Instagram, and TikTok when exports arrive.
- [ ] Evaluate cross-platform features and specify testable statistical hypotheses.
- [ ] Engineer final analytical variables and hypotheses.
- [ ] Perform EDA, statistical inference, and sensitivity analyses.
- [ ] Publish visualizations and final report.

**Course deadline:** 10 January 2027. Raw personal data will not be uploaded even when the repository is public.

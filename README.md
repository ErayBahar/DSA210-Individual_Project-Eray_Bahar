# DSA210 — Individual Data Science Project

**Student:** Eray Bahar  
**Course:** DSA210 — Introduction to Data Science  
**University:** Sabancı University  
**Academic Year:** 2026–2027

> **Milestone 01 (15 December 2026):** Personal data acquisition, cross-platform coverage audits, and automated data-quality assessment.

## Selected project

**The Anatomy of an Obsession: How Digital Interests Emerge, Intensify, Fade, and Return**

The study examines recurring themes in personal Google Search and YouTube histories, measuring how topic-specific activity concentrates, subsides, and returns. “Obsession” is a narrative metaphor for recorded attention bursts, **not a clinical or psychological diagnosis**.

The primary research questions concern burst concentration, recurrence, and cross-platform temporal patterns. The design is exploratory, with explicit null models and sensitivity checks. See [the research protocol](reports/research_protocol.md).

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

## Milestone 02 — Spotify and Instagram coverage audit

Completed **23 December 2026**. Two further personal-data exports were audited with local-only Python scripts.

- **Spotify:** 3,588 dated listening records, 1,003 track IDs, 428 artist labels, and complete recorded duration/skip fields. About **94%** of events are concentrated in **October–December 2026**, so long-term listening conclusions require special caution.
- **Instagram:** 4,744 candidate message records (4,731 dated), 166 likes, 44 saved-content records, 24 comments and 936 follower/following-related entries. Story-related records remain **candidate metadata**, not confirmed posted stories.
- **Cross-platform comparability:** October–November 2026 is the strongest fully observed Spotify+Instagram overlap available from these audits. Google activity supports longer-term analysis; TikTok remains an optional incoming source.

Read the [detailed Milestone 02 audit](audits/2026-12-23_spotify_instagram_audit.md), its [aggregate results](audits/spotify_instagram_aggregate_v2.json), and the local-only [Spotify/Instagram audit code](scripts/audit_spotify_instagram_v2.py).

## Milestone 03 — selected research scope

**Project:** The Anatomy of an Obsession: How Digital Interests Emerge, Intensify, Fade, and Return.

The project now centers on text-bearing Google Search and dedicated YouTube watch histories. Initial feasibility and time-shuffled null comparisons identified candidate recurring activity bursts. Topic separation was weak, so the next step is testing alternative topic counts and burst thresholds before making final claims.

See [the research protocol](reports/research_protocol.md) and the [local-only sensitivity script](scripts/dsa210_obsession_sensitivity_v3.py). Private searches, video titles, cluster labels, and individual topic timelines are never published.

## Reproducible processing code

The scripts in [scripts/](scripts/) provide the local historical-data audit pipeline. They operate on personally obtained exports and write local diagnostics or private intermediate files. Commands and workflow are documented in [scripts/README.md](scripts/README.md).

**No personal activity histories, individual transactions, bank PDFs, or account exports are stored in this repository.** The inputs remain local and private. Public artifacts contain only scripts, aggregated counts, and methodological documentation.

## Progress

- [x] Submit permanent GitHub repository URL.
- [x] Acquire Google Takeout and historical card statements.
- [x] Audit Search and YouTube record counts, metadata, and overlap.
- [x] Extract bank transaction candidates and classify uncertainty automatically.
- [x] Document a privacy-safe GitHub milestone.
- [x] Audit Spotify and Instagram exports.
- [ ] Audit TikTok if the export arrives in time and contains relevant activity.
- [x] Select research scope and exploratory research questions.
- [ ] Validate topic-count, burst-threshold and lexical-coherence sensitivity.
- [ ] Engineer final analytical variables and hypotheses.
- [ ] Perform EDA, statistical inference, and sensitivity analyses.
- [ ] Publish visualizations and final report.

**Course deadline:** 10 January 2027. Raw personal data will not be uploaded even when the repository is public.

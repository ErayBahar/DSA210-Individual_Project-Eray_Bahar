# DSA210 Research Protocol — Milestone 03

## The Anatomy of an Obsession: How Digital Interests Emerge, Intensify, Fade, and Return

**Study:** exploratory, single-individual analysis of historical digital activity  
**Research period:** 1 June 2025–30 November 2026 (main analysis)  
**Status:** project scope selected; semantic and specification robustness checks in progress

### Central research question

How do recurring themes in an individual's recorded digital activity develop temporal bursts, subside, and return, and how does this structure differ between Google Search and YouTube?

The word *obsession* is a narrative metaphor, **not a psychological or clinical diagnosis**. The study measures **recorded topic-specific digital activity**, not emotional investment, internal thought, or all offline interests.

### Study population and data

- **Google Search (My Activity):** historical records containing recognizable query text, when available.
- **YouTube dedicated watch history:** dated events with recognizable video titles and video IDs.
- **Optional future extension:** TikTok, if received with sufficiently complete event timestamps and interpretable content. Spotify and Instagram are not required for the central design.
- **Exclude from the main topic model:** financial records, private messages, and unrelated social account metadata.

YouTube My Activity overlaps with the dedicated watch export and must **not** be added as though it were an independent stream of watches. The main time window was chosen because older histories are sparse and December 2026 is partial.

### Research questions

**RQ1 — Concentration.** Does topic-specific activity form more unusually concentrated weeks than a time-shuffled baseline that preserves platform/month activity?

**RQ2 — Recurrence.** Do elevated-interest episodes return after quiet periods more frequently than the same null baseline?

**RQ3 — Platform dynamics (exploratory).** How do search and video events for a common lexical theme relate across weeks? Do they coincide more or less often than expected by chance? Can temporal lead/lag patterns be described without causal language?

### Units of analysis

- **Input event:** one dated, text-usable search or watched-video history record.
- **Document:** a distinct normalized search query or video ID, used to fit lexical topics once regardless of its repeated activity events.
- **Topic:** an unsupervised grouping of distinct documents based on TF-IDF word and character n-grams. Topics are **lexical proxies**, not verified semantic concepts.
- **Topic-week:** weekly count and diversity of events assigned to a topic.
- **Episode / recurrence candidate:** consecutive or separated bursts under the operational definition below.

### Provisional operational definitions

A topic qualifies for temporal study if it contains at least **eight distinct documents** and spans **eight distinct dates**.

A **burst week** requires all of the following:

1. At least **six** recorded events assigned to that topic.
2. At least **three** distinct content documents that week.
3. At least **ten** total usable events across all topics that week.
4. The topic's fraction of weekly events is **at least twice** its fraction of all modeled events.

A **return candidate** requires two burst weeks at least **28 days apart** with at least **two observed non-burst weeks** between them.

These definitions are *heuristic* and were developed during exploratory analysis; they must be stress-tested rather than presented as independently preregistered thresholds.

### Modeling and diagnostics

Baseline models combine word (1–2-gram) and character (3–4-gram) TF-IDF with MiniBatchKMeans. In the feasibility stage, **K=80** produced:

- 37,425 usable text-bearing activity events; 28,803 distinct documents.
- 35 eligible lexical clusters; 31 with at least three distinct documents from both platforms.
- Two-seed clustering adjusted Rand index **0.759**.
- Sample cosine silhouette **0.0244**, a major limitation: stable partitions are not necessarily well-separated or semantically meaningful.

An independent semantic ground-truth evaluation has **not** been conducted. Automated lexical-anchor checks only measure within-cluster repeated vocabulary and do **not** solve this limitation.

### Exploratory null-model findings (not final inference)

The within-month/platform shuffle preserves daily platform event volume and each month's source-document frequencies while permuting which documents occur at which timestamps. With 99 exploratory permutations:

| Metric | Observed | Null mean | Upper-tail empirical p |
|---|---:|---:|---:|
| Total burst weeks | 214 | 181.46 | 0.010 |
| Topics with return candidates | 32 | 26.98 | 0.010 |
| Topics with any burst | 32 | 31.49 | 0.600 |
| Search/video same-week topic cells | 500 | 563.14 | 1.000 |

The same-week cross-platform cells are **below** the null mean; an upper-tail test cannot support a claim that search and viewing systematically coincide. A lower-tail test and multiple-specification checks are needed before discussing a negative association.

Permutation p-values are exploratory and do **not** account for all model/specification selection, imperfect activity logging, or multiple comparisons. The minimum possible p-value at 99 permutations is **0.010**.

### Sensitivity tests, Milestone 03

The `dsa210_obsession_sensitivity_v3.py` local-only script automatically tests:

- Topic count **K = 40, 80, 120**.
- The original **within-month, within-platform null model** at each topic count.
- Burst concentration thresholds of **1.5×, 2.0×, 2.5×** baseline share at K=80.
- A lexical anchorability proxy, clearly labeled as **not semantic validation**.
- Both tails for cross-platform coincidence rather than interpreting only the upper tail.

Important: Run the script locally. Review aggregate terminal output before publishing selected results. Do not move private report JSON into this repository.

### Next research deliverables

1. Interpret robustness sensitivity and settle a *descriptive*, not causal, finding structure.
2. Build privacy-safe visuals of topic lifecycles, event concentration, return intervals and platform contrast.
3. Quantify uncertainty and discuss selective history coverage, time zones, overlapping exports and weak lexical separation.
4. Release reproducible scripts and redacted/aggregate charts only, not private queries, video titles, or individual topic-event timelines.
5. Prepare the final presentation and report.

### Privacy policy

All original exports, private event tables, documents, video identifiers, cluster terms and per-topic histories remain on the researcher's machine. Public GitHub files contain methodology, generic processing code and privacy-reviewed aggregate statistics only. Individual-level browsing and messaging histories are not uploaded.

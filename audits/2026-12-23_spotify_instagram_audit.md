# Milestone 02 — Spotify and Instagram export audit

**Audit recorded:** 23 December 2026  
**Input:** Two privately held Spotify and Instagram export archives  
**Procedure:** Local-only scripts `scripts/audit_spotify_instagram.py` and `scripts/audit_spotify_instagram_v2.py`  
**Published:** Aggregate record counts, availability metrics and data-quality notes only.

## Spotify: listening event diagnostics

| Measure | Value |
| --- | ---: |
| Recognized listening events | 3,588 |
| Dated listening events | 3,588 |
| Export record date range | 2021-09-08 to 2026-12-17 |
| Active dates, all years | 138 |
| Unique track IDs, all years | 1,003 |
| Unique artist labels, all years | 428 |
| Skip flag true / false / missing | 829 / 2,759 / 0 |
| `ms_played` >= 30 seconds | 3,088 |
| `ms_played` 1–29 seconds | 486 |
| `ms_played` == 0 | 14 |
| Missing/invalid duration | 0 |
| Identical event fingerprints (possible duplicates; retained) | 3 |
| Events in June 2025–November 2026 window | 2,474 |
| Unique track IDs in this window | 775 |
| Sum of recorded duration in this window | 128.3 hours |

**Yearly counts:** 2021: 6; 2023: 77; 2024: 127; 2025: 6; 2026: 3,372.

**Recent months:** October 2026: 852; November: 1,616; December (partial through 17 Dec): 904.

Thus **3,372 / 3,588 (~94%)** of detected events occur during October–December 2026. An old earliest timestamp does **not** imply continuous historical coverage. Missing earlier listening events may be an export/retention limitation rather than inactivity.

Recorded play duration and skip labels support analysis of discovery and repetition within observed periods, but do not prove preferences, mood or engagement. `ms_played` represents reported event duration, not independently verified exposure.

## Instagram: structured history diagnostics

| Category | Candidate records | Dated records | Main-window records | Main-window active days |
| --- | ---: | ---: | ---: | ---: |
| Messages (event metadata) | 4,744 | 4,731 | 4,555 | 295 |
| Likes | 166 | 166 | 161 | 102 |
| Saved content | 44 | 44 | 43 | 36 |
| Comments | 24 | 24 | 24 | 6 |
| Followers/following events | 936 | 936 | 201 | 127 |
| Search history | 24 | 24 | 2 | 2 |
| Stories *candidate* metadata | 3,493 | 3,493 | 1,212 | 174 |
| Posts/media *candidate* metadata | 60 | 5 | 5 | 4 |
| Advertising/interests | 341 | 334 | 0 | 0 |
| Other account/activity history | 96 | 92 | 46 | 19 |
| Other structured account data | 526 | 210 | 8 | 7 |

**Window definition:** June 2025–November 2026, for comparison with the earlier Google audit. Most Instagram message records actually cover December 2025–December 2026. Instagram records are **not guaranteed to represent all platform activity**, and date coverage may reflect account-export options or retention.

### Message-structure availability

- 63 message-bearing structured files.
- 58 distinct sender **labels** (not independently verified unique people or relationships).
- 4,543 records with non-empty content fields.
- 840 records with share fields.
- 442 records with reaction fields.

The audit **does not inspect, display or publish message contents or usernames**. A message is an event, not a conversation; aggregate counts also do not establish reciprocity, closeness, intention or emotional state. Relationship-level analysis would require careful privacy protection and checking sender/direction semantics locally.

### Key correction after first audit

The first parser mistakenly grouped some filenames containing `history` under `Stories metadata` because `story` is a substring of `history`. The second audit used explicit `story`/`stories` filename or folder tokens, producing **3,493 candidate story-related records across two structured files**. These are *not* confirmed to be individual stories the account owner posted; container structure must be confirmed before making that interpretation.

## Comparison and appropriate units of analysis

1. Spotify's event density is mostly October–December 2026, whereas Instagram messages span roughly one year. For cross-platform tests, the **October–November 2026 overlap** is the principal full-month comparison window for Spotify plus Instagram. December 2026 is partial.
2. Google Search and YouTube provide much broader daily coverage across June 2025–November 2026, but sources can overlap internally. Do not sum partially duplicated YouTube exports.
3. Define each measure's denominator explicitly: events, recorded active days, track IDs, sender labels, or months. These are different quantities.
4. Analyze one individual's longitudinal observations using repeated-measures/time-series-aware approaches; thousands of events are not thousands of independent participants.
5. Keep TikTok available as an optional later source; its export is still pending.

## Processing and privacy

The local audit read JSON/CSV structures from ZIP archives without writing any event-level records or uploading contents. The two public scripts used for the audit are included in `scripts/`. Personal exports, conversation contents, contact identities, song titles, private CSVs, and account identifiers are deliberately excluded from GitHub.

**Interpretation:** This is an audit of available exported records and fields, not a completed statistical study or a validated comprehensive account history.

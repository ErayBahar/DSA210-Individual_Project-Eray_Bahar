# Private data policy

Raw account exports, statements, transaction records and other individual-level files are stored privately on the researcher's computer, **not** in GitHub.

Private examples: Google Takeout HTML/JSON, individual searches and video histories, bank PDFs and merchant-level CSVs, and Spotify / Instagram / TikTok exports.

The public repository contains scripts, methodology, aggregate statistics, and eventually a non-identifying analysis. If example inputs are needed, use synthetic rows. Never upload personal files intending to delete them afterward; a Git commit may retain the content permanently.

The root `.gitignore` provides common exclusions, but always check `git status` / staged paths before pushing.

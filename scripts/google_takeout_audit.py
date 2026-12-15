"""Privacy-preserving audit of four Google Takeout HTML activity histories.

Run on Windows: py google_takeout_audit.py "C:\\Takeout\\Takeout"
Requires Python 3.9+ and no third-party packages.
Prints only counts and date coverage; never prints URLs, searches or titles.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import re

MONTHS = {
    "jan": 1, "january": 1, "ocak": 1, "oca": 1,
    "feb": 2, "february": 2, "şubat": 2, "şub": 2, "subat": 2,
    "mar": 3, "march": 3, "mart": 3,
    "apr": 4, "april": 4, "nisan": 4, "nis": 4,
    "may": 5, "mayıs": 5, "mayis": 5,
    "jun": 6, "june": 6, "haziran": 6, "haz": 6,
    "jul": 7, "july": 7, "temmuz": 7, "tem": 7,
    "aug": 8, "august": 8, "ağustos": 8, "agu": 8, "ağu": 8, "agustos": 8,
    "sep": 9, "september": 9, "eylül": 9, "eyl": 9, "eylul": 9,
    "oct": 10, "october": 10, "ekim": 10, "eki": 10,
    "nov": 11, "november": 11, "kasım": 11, "kas": 11, "kasim": 11,
    "dec": 12, "december": 12, "aralık": 12, "ara": 12, "aralik": 12,
}
MONTH_PATTERN = r"[A-Za-zÇĞİÖŞÜçğıöşü]+\. ?"
# Month/day/year (English) or day/month/year (Turkish), with optional comma.
ENG_DATE = re.compile(r"\b([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(\d{1,2}),?\s+(20\d{2})\b")
TR_DATE = re.compile(r"\b(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(20\d{2})\b")
ISO_DATE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")


def get_date(text: str) -> date | None:
    for match in ISO_DATE.finditer(text):
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            continue
    for match in ENG_DATE.finditer(text):
        month = MONTHS.get(match.group(1).casefold())
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(2)))
            except ValueError:
                continue
    for match in TR_DATE.finditer(text):
        month = MONTHS.get(match.group(2).casefold())
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                continue
    return None


class TakeoutHTMLAudit(HTMLParser):
    """Count Google Takeout's outer-cell records without preserving content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.parts: list[str] = []
        self.count = 0
        self.dates: Counter[date] = Counter()
        self.without_date = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "div":
            return
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if self.depth:
            self.depth += 1
        elif "outer-cell" in classes:
            self.depth = 1
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "div" or not self.depth:
            return
        self.depth -= 1
        if not self.depth:
            self.count += 1
            record_date = get_date(" ".join(self.parts))
            if record_date:
                self.dates[record_date] += 1
            else:
                self.without_date += 1
            self.parts = []


def find_source(root: Path, components: tuple[str, ...], file_hint: str) -> Path | None:
    folder = root.joinpath(*components)
    if not folder.is_dir():
        return None
    all_html = [p for p in folder.iterdir() if p.is_file() and p.suffix.casefold() in {".html", ".htm"}]
    matches = [p for p in all_html if file_hint.casefold() in p.stem.casefold()]
    return sorted(matches)[0] if matches else None


def audit(path: Path) -> TakeoutHTMLAudit:
    parser = TakeoutHTMLAudit()
    with path.open("r", encoding="utf-8-sig", errors="replace") as file:
        while chunk := file.read(1_000_000):
            parser.feed(chunk)
    parser.close()
    return parser


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", default=r"C:\Takeout\Takeout", help="Folder containing Etkinliğim and YouTube ve YouTube Music")
    args = cli.parse_args()
    root = Path(args.root)
    sources = [
        ("Google Search (My Activity)", ("Etkinliğim", "Arama"), "Etkinliğim"),
        ("YouTube (My Activity)", ("Etkinliğim", "YouTube"), "Etkinliğim"),
        ("YouTube watch history", ("YouTube ve YouTube Music", "geçmiş"), "izleme geçmişi"),
        ("YouTube search history", ("YouTube ve YouTube Music", "geçmiş"), "arama geçmişi"),
    ]
    print("GOOGLE TAKEOUT DATA AUDIT — counts and dates only; no personal content\n")
    print(f"Takeout root found: {root.is_dir()}\n")
    if not root.is_dir():
        print("Check your extracted folder and supply its path as the first argument.")
        return
    for title, folder, hint in sources:
        print(f"--- {title} ---")
        found = find_source(root, folder, hint)
        if not found:
            print("HTML file not found; check the folder/file names.\n")
            continue
        result = audit(found)
        print(f"File size: {found.stat().st_size / 1024 / 1024:.1f} MiB")
        print(f"Detected activity records: {result.count:,}")
        print(f"Records with parsed dates: {sum(result.dates.values()):,}")
        if result.dates:
            print(f"Earliest dated record: {min(result.dates).isoformat()}")
            print(f"Latest dated record: {max(result.dates).isoformat()}")
            print(f"Distinct active dates: {len(result.dates):,}")
            by_year = Counter({year: sum(n for day, n in result.dates.items() if day.year == year)
                               for year in sorted({d.year for d in result.dates})})
            print("Records by year: " + ", ".join(f"{year}: {n:,}" for year, n in by_year.items()))
        if result.without_date:
            print(f"Records without recognized dates: {result.without_date:,}")
        if result.count == 0:
            print("NOTE: This HTML file does not use the expected 'outer-cell' structure; count is unavailable, not necessarily zero.")
        print()
    print("Dates are inferred from visible activity labels. Treat any low parsing coverage as a format issue.")
    print("YouTube My Activity and watch-history records may overlap; do not add their counts together.")


if __name__ == "__main__":
    main()

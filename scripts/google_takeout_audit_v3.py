"""Local-only DSA210 Google Takeout audit: content capability and dedup diagnostics.

Usage:
  py google_takeout_audit_v3.py "C:\\Takeout\\Takeout"

Only aggregates are printed. Raw query text, URLs, video titles, and IDs are
never printed, written, or sent anywhere. Standard library only.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import urlparse, parse_qs

MONTHS = {
    'jan': 1, 'january': 1, 'ocak': 1, 'oca': 1, 'feb': 2, 'february': 2,
    'şubat': 2, 'şub': 2, 'subat': 2, 'mar': 3, 'march': 3, 'mart': 3,
    'apr': 4, 'april': 4, 'nisan': 4, 'nis': 4, 'may': 5, 'mayıs': 5,
    'mayis': 5, 'jun': 6, 'june': 6, 'haziran': 6, 'haz': 6,
    'jul': 7, 'july': 7, 'temmuz': 7, 'tem': 7,
    'aug': 8, 'august': 8, 'ağustos': 8, 'ağu': 8, 'agu': 8,
    'agustos': 8, 'sep': 9, 'september': 9, 'eylül': 9, 'eyl': 9,
    'eylul': 9, 'oct': 10, 'october': 10, 'ekim': 10, 'eki': 10,
    'nov': 11, 'november': 11, 'kasım': 11, 'kas': 11, 'kasim': 11,
    'dec': 12, 'december': 12, 'aralık': 12, 'ara': 12, 'aralik': 12,
}
ISO_DATE = re.compile(r'\b(20\d{2})-(\d{2})-(\d{2})\b')
ENG_DATE = re.compile(r'\b([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(\d{1,2}),?\s+(20\d{2})\b')
TR_DATE = re.compile(r'\b(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(20\d{2})\b')

def get_date(s: str) -> date | None:
    for m in ISO_DATE.finditer(s):
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            pass
    for pattern, english in ((ENG_DATE, True), (TR_DATE, False)):
        for m in pattern.finditer(s):
            month = MONTHS.get((m[1] if english else m[2]).casefold())
            if month:
                try:
                    return date(int(m[3]), month, int(m[2] if english else m[1]))
                except ValueError:
                    pass
    return None

def youtube_id(href: str) -> str | None:
    try:
        u = urlparse(href)
        host = (u.hostname or '').lower()
        if host in ('youtu.be', 'www.youtu.be'):
            vid = u.path.strip('/').split('/')[0]
        elif host == 'youtube.com' or host.endswith('.youtube.com') or host.endswith('.youtube-nocookie.com'):
            if u.path.rstrip('/') == '/watch':
                vid = parse_qs(u.query).get('v', [None])[0]
            elif u.path.startswith(('/shorts/', '/live/')):
                vid = u.path.strip('/').split('/')[1]
            else:
                return None
        else:
            return None
        return vid if vid and re.fullmatch(r'[\w-]{8,20}', vid) else None
    except (ValueError, IndexError):
        return None

class AuditParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.text_parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.in_anchor = False
        self.anchor_parts: list[str] = []
        self.anchor_href = ''
        self.events: list[tuple[date | None, str | None]] = []
        self.total = 0
        self.with_dated = 0
        self.with_links = 0
        self.linked_text = 0
        self.google_query_url = 0
        self.with_video = 0
        self.dates = Counter()
        self.video_ids = Counter()
        self.video_days: set[tuple[str, date]] = set()
        self.link_domain = Counter()
        self.having_multiple_links = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'div':
            if self.depth:
                self.depth += 1
            elif 'outer-cell' in (a.get('class') or '').split():
                self.depth = 1
                self.text_parts = []
                self.links = []
        if self.depth and tag == 'a' and a.get('href'):
            self.in_anchor = True
            self.anchor_href = a['href']
            self.anchor_parts = []
    def handle_data(self, s):
        if self.depth:
            self.text_parts.append(s)
            if self.in_anchor:
                self.anchor_parts.append(s)
    def handle_endtag(self, tag):
        if tag == 'a' and self.in_anchor and self.depth:
            self.links.append((self.anchor_href, ' '.join(self.anchor_parts).strip()))
            self.in_anchor = False
            self.anchor_parts = []
            self.anchor_href = ''
        if tag != 'div' or not self.depth:
            return
        self.depth -= 1
        if self.depth:
            return
        self._finish()
    def _finish(self):
        self.total += 1
        d = get_date(' '.join(self.text_parts))
        if d:
            self.with_dated += 1
            self.dates[d] += 1
        if self.links:
            self.with_links += 1
        if len(self.links) > 1:
            self.having_multiple_links += 1
        if any(len(text.strip()) >= 3 for _, text in self.links):
            self.linked_text += 1
        has_search_url = False
        ids = set()
        for href, _ in self.links:
            try:
                u = urlparse(href)
                host = (u.hostname or '').lower()
                if host:
                    # Report high-level domains, not private domains or URLs.
                    if 'google.' in host: self.link_domain['Google'] += 1
                    elif 'youtube.' in host or host == 'youtu.be': self.link_domain['YouTube'] += 1
                    else: self.link_domain['Other'] += 1
                if ('google.' in host and u.path.startswith('/search')
                    and bool(parse_qs(u.query).get('q'))):
                    has_search_url = True
            except ValueError:
                pass
            v = youtube_id(href)
            if v:
                ids.add(v)
        if has_search_url:
            self.google_query_url += 1
        if ids:
            self.with_video += 1
            self.video_ids.update(ids)
            if d:
                self.video_days.update((v, d) for v in ids)
        self.text_parts = []
        self.links = []
    def close(self):
        super().close()
        # Dates and IDs stay in memory only; raw data are never persisted.


def find_file(root: Path, dirs: list[str], key: str) -> Path | None:
    parent = root.joinpath(*dirs)
    if not parent.is_dir():
        return None
    options = sorted(p for p in parent.iterdir()
                     if p.is_file() and p.suffix.lower() in ('.html', '.htm')
                     and key.casefold() in p.stem.casefold())
    return options[0] if options else None

def load(path: Path) -> AuditParser:
    parser = AuditParser()
    with path.open('r', encoding='utf-8-sig', errors='replace') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), ''):
            parser.feed(chunk)
    parser.close()
    return parser

def print_report(label: str, r: AuditParser):
    print(f'\n{label}: {r.total:,} events')
    print(f'  With dates: {r.with_dated:,} ({r.with_dated/max(1,r.total)*100:.1f}%)')
    print(f'  With hyperlinks: {r.with_links:,}')
    print(f'  With nonempty linked text: {r.linked_text:,}')
    print(f'  With Google Search query in link: {r.google_query_url:,}')
    print(f'  With YouTube video ID: {r.with_video:,}')
    print(f'  With more than one link: {r.having_multiple_links:,}')
    if r.video_ids:
        repeated_video_ids = sum(1 for n in r.video_ids.values() if n > 1)
        repeat_excess = sum(n - 1 for n in r.video_ids.values() if n > 1)
        print(f'  Unique videos: {len(r.video_ids):,}')
        print(f'  Video IDs seen >1 time: {repeated_video_ids:,}')
        print(f'  Additional events after first sighting: {repeat_excess:,}')
    in_window = [day for day in r.dates if date(2025,6,1) <= day <= date(2026,11,30)]
    print(f'  Active dates June 2025–November 2026: {len(in_window):,}')
    print(f'  Events June 2025–November 2026: {sum(r.dates[d] for d in in_window):,}')

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('takeout_root', nargs='?', default=r'C:\Takeout\Takeout')
    args = cli.parse_args()
    root = Path(args.takeout_root)
    if not root.is_dir():
        print('ERROR: Takeout root folder was not found.')
        return
    specs = [
        ('Google Search', ['Etkinliğim', 'Arama'], 'Etkinliğim'),
        ('YouTube My Activity', ['Etkinliğim', 'YouTube'], 'Etkinliğim'),
        ('YouTube watches', ['YouTube ve YouTube Music', 'geçmiş'], 'izleme geçmişi'),
        ('YouTube searches', ['YouTube ve YouTube Music', 'geçmiş'], 'arama geçmişi'),
    ]
    print('GOOGLE TAKEOUT AUDIT V3 — aggregate feature availability / overlap')
    print('No searches, video titles, personal text, URLs, or video IDs are printed or saved.')
    found: dict[str, AuditParser] = {}
    for label, folders, needle in specs:
        p = find_file(root, folders, needle)
        if not p:
            print(f'\n{label}: FILE NOT FOUND')
            continue
        try:
            result = load(p)
        except (OSError, UnicodeError) as err:
            print(f'\n{label}: unable to read file ({type(err).__name__})')
            continue
        found[label] = result
        print_report(label, result)
    if 'YouTube My Activity' in found and 'YouTube watches' in found:
        a, b = found['YouTube My Activity'], found['YouTube watches']
        shared = set(a.video_ids) & set(b.video_ids)
        shared_days = a.video_days & b.video_days
        print('\nCROSS-EXPORT OVERLAP (do NOT sum YouTube sources):')
        print(f'  Video IDs shared by both exports: {len(shared):,}')
        print(f'  Shared (video ID, calendar date) combinations: {len(shared_days):,}')
        print('  Shared ID+date is not definitive event-level duplication; timestamps may be needed.')
    if 'Google Search' in found and 'YouTube watches' in found:
        a, b = found['Google Search'], found['YouTube watches']
        rng = lambda x: {d for d in x.dates if date(2025,6,1) <= d <= date(2026,11,30)}
        sa, sb = rng(a), rng(b)
        print('\nCROSS-PLATFORM COVERAGE (June 2025–Nov 2026):')
        print(f'  Both active: {len(sa & sb):,} calendar dates')
        print(f'  Search only: {len(sa - sb):,}; YouTube only: {len(sb - sa):,}')
    print('\nINTERPRETATION: Text-bearing links only indicate potential content fields.')
    print('A later manual structure check is required before claiming queries/titles are extractable.')

if __name__ == '__main__':
    main()

"""Private metadata-only audit of Google Takeout histories (no content is printed or saved).

Run: py google_takeout_audit_v2.py "C:\\Takeout\\Takeout"
Standard library only; handles Turkish and English Takeout dates.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import re

MONTHS = {
    'jan': 1,'january':1,'ocak':1,'oca':1,'feb':2,'february':2,'şubat':2,'şub':2,'subat':2,
    'mar':3,'march':3,'mart':3,'apr':4,'april':4,'nisan':4,'nis':4,'may':5,'mayıs':5,'mayis':5,
    'jun':6,'june':6,'haziran':6,'haz':6,'jul':7,'july':7,'temmuz':7,'tem':7,
    'aug':8,'august':8,'ağustos':8,'ağu':8,'agu':8,'agustos':8,
    'sep':9,'september':9,'eylül':9,'eyl':9,'eylul':9,'oct':10,'october':10,'ekim':10,'eki':10,
    'nov':11,'november':11,'kasım':11,'kas':11,'kasim':11,'dec':12,'december':12,'aralık':12,'ara':12,'aralik':12
}
ISO_DATE=re.compile(r'\b(20\d{2})-(\d{2})-(\d{2})\b')
ENG_DATE=re.compile(r'\b([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(\d{1,2}),?\s+(20\d{2})\b')
TR_DATE=re.compile(r'\b(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(20\d{2})\b')

def get_date(s: str) -> date | None:
    for m in ISO_DATE.finditer(s):
        try: return date(int(m[1]),int(m[2]),int(m[3]))
        except ValueError: continue
    for pattern,english in [(ENG_DATE,True),(TR_DATE,False)]:
        for m in pattern.finditer(s):
            month=MONTHS.get((m[1] if english else m[2]).casefold())
            if month:
                try: return date(int(m[3]),month,int(m[2] if english else m[1]))
                except ValueError: continue
    return None

def video_id(href: str) -> str | None:
    try:
        u=urlparse(href)
        host=(u.hostname or '').lower()
        if host in {'youtu.be','www.youtu.be'}:
            v=u.path.strip('/').split('/')[0]
        elif host.endswith('youtube.com') or host.endswith('youtube-nocookie.com'):
            if u.path in ('/watch','/watch/'):
                v=parse_qs(u.query).get('v',[None])[0]
            elif u.path.startswith(('/shorts/','/live/')):
                v=u.path.strip('/').split('/')[1]
            else: return None
        else: return None
        return v if v and re.fullmatch(r'[\w-]{8,20}',v) else None
    except (ValueError,IndexError):
        return None

class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth=0
        self.parts=[]
        self.links=[]
        self.total=0
        self.dates=Counter()
        self.months=Counter()
        self.with_links=0
        self.with_video_id=0
        self.video_id_counts=Counter()
        self.without_date=0
    def handle_starttag(self,tag,attrs):
        attributes=dict(attrs)
        if tag=='div':
            if self.depth: self.depth+=1
            elif 'outer-cell' in (attributes.get('class') or '').split():
                self.depth=1
                self.parts=[]
                self.links=[]
        if self.depth and tag=='a' and attributes.get('href'):
            self.links.append(attributes['href'])
    def handle_data(self,data):
        if self.depth: self.parts.append(data)
    def handle_endtag(self,tag):
        if tag!='div' or not self.depth: return
        self.depth-=1
        if self.depth: return
        self.total+=1
        d=get_date(' '.join(self.parts))
        if d:
            self.dates[d]+=1
            self.months[d.strftime('%Y-%m')]+=1
        else:
            self.without_date+=1
        if self.links: self.with_links+=1
        ids={v for href in self.links if (v:=video_id(href))}
        if ids:
            self.with_video_id+=1
            for v in ids:self.video_id_counts[v]+=1
        self.parts=[]
        self.links=[]

def find_html(root:Path,dirs:list[str],needle:str):
    p=root.joinpath(*dirs)
    if not p.is_dir():return None
    f=[x for x in p.iterdir() if x.is_file() and x.suffix.lower() in ('.htm','.html') and needle.casefold() in x.stem.casefold()]
    return sorted(f)[0] if f else None

def audit(p:Path):
    parser=Parser()
    with p.open('r',encoding='utf-8-sig',errors='replace') as f:
        while True:
            chunk=f.read(1024*1024)
            if not chunk: break
            parser.feed(chunk)
    parser.close()
    return parser

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',nargs='?',default=r'C:\Takeout\Takeout')
    args=cli.parse_args()
    root=Path(args.root)
    if not root.is_dir():
        print('Takeout folder does not exist:',root)
        return
    specs=[
      ('Google Search',['Etkinliğim','Arama'],'Etkinliğim'),
      ('YouTube My Activity',['Etkinliğim','YouTube'],'Etkinliğim'),
      ('YouTube watches',['YouTube ve YouTube Music','geçmiş'],'izleme geçmişi'),
      ('YouTube searches',['YouTube ve YouTube Music','geçmiş'],'arama geçmişi'),
    ]
    results={}
    print('GOOGLE TAKEOUT AUDIT V2 — aggregate diagnostics only (no personal content)')
    for label,dirs,needle in specs:
        p=find_html(root,dirs,needle)
        if not p:
            print(f'\n{label}: file not found')
            continue
        r=audit(p)
        results[label]=r
        print(f'\n{label}: {r.total:,} records; {r.without_date:,} unparsed dates')
        print(f'  Records containing a link: {r.with_links:,}/{r.total:,}')
        if label in ('YouTube watches','YouTube My Activity'):
            print(f'  Records with recognizable YouTube video ID: {r.with_video_id:,}')
            if r.video_id_counts:
                unique=len(r.video_id_counts)
                repeat=sum(n for n in r.video_id_counts.values() if n>1)
                print(f'  Distinct video IDs: {unique:,}; plays of repeated video IDs: {repeat:,}')
        if r.dates:
            print(f'  First/last dated record: {min(r.dates)} / {max(r.dates)}')
            print(f'  Active days since 2025-01-01: {len({d for d in r.dates if d>=date(2025,1,1)}):,}')
    if not results:
        return
    months=sorted(set().union(*(set(r.months) for r in results.values())))
    months=[m for m in months if m>='2025-01']
    print('\nMONTHLY EVENTS (2025 onward)')
    print('month      GoogleSearch  YTWatch  YTSearch  YTMyActivity')
    mapping=[results.get(x) for x in ('Google Search','YouTube watches','YouTube searches','YouTube My Activity')]
    for m in months:
        print(f'{m}   '+ '   '.join(f'{(r.months[m] if r else 0):>8,}' for r in mapping))
    if 'Google Search' in results and 'YouTube watches' in results:
        a=results['Google Search'].dates
        b=results['YouTube watches'].dates
        overlap={d for d in a if d in b and d>=date(2025,1,1)}
        print(f'\nDates containing both Google searches and YouTube watches (2025+): {len(overlap):,}')
    print('\nINTERPRETATION NOTES:')
    print('  Video IDs and links indicate *potential* title/topic features; no text has been inspected.')
    print('  Repeated videos are counted across the entire available history, not necessarily repeat sessions.')
    print('  YouTube My Activity can duplicate watches and searches; do not sum source counts.')
    print('  The script reads files locally and outputs only aggregate numbers and dates.')

if __name__=='__main__': main()

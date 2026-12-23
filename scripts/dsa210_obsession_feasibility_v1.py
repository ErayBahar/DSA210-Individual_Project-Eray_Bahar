#!/usr/bin/env python3
r"""DSA210: privacy-preserving lexical topic / interest-lifecycle feasibility test.

Reads local Google Takeout HTML; outputs only aggregate diagnostics (no queries,
video titles, video IDs, topic labels or per-event data). Does NOT access network.

PowerShell:
 py "$env:USERPROFILE\Downloads\dsa210_obsession_feasibility_v1.py" --google "C:\Takeout\Takeout"

Dependency: scikit-learn + numpy + scipy. If not installed:
 py -m pip install scikit-learn

All text and identifiers stay in RAM; a summary JSON with numbers only is written
under C:\DSA210Private\obsession_feasibility_v1. No manual labeling is required.
This evaluates LEXICAL coherence, not verified psychological obsessions or semantic
understanding (e.g. English/Turkish synonyms).
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import random
import re
import statistics
from urllib.parse import urlparse, parse_qs

START, END = date(2025, 6, 1), date(2026, 11, 30)
MONTHS = {
    'jan': 1, 'january': 1, 'ocak': 1, 'oca': 1,
    'feb': 2, 'february': 2, 'şubat': 2, 'şub': 2, 'subat': 2,
    'mar': 3, 'march': 3, 'mart': 3,
    'apr': 4, 'april': 4, 'nisan': 4, 'nis': 4,
    'may': 5, 'mayıs': 5, 'mayis': 5,
    'jun': 6, 'june': 6, 'haziran': 6, 'haz': 6,
    'jul': 7, 'july': 7, 'temmuz': 7, 'tem': 7,
    'aug': 8, 'august': 8, 'ağustos': 8, 'ağu': 8, 'agu': 8,
    'sep': 9, 'september': 9, 'eylül': 9, 'eyl': 9,
    'oct': 10, 'october': 10, 'ekim': 10, 'eki': 10,
    'nov': 11, 'november': 11, 'kasım': 11, 'kas': 11,
    'dec': 12, 'december': 12, 'aralık': 12, 'ara': 12, 'aralik': 12,
}
ISO = re.compile(r'\b(20\d{2})-(\d\d)-(\d\d)\b')
ENG = re.compile(r'\b([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(\d{1,2}),?\s+(20\d{2})\b')
TR = re.compile(r'\b(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\.?\s+(20\d{2})\b')
WORDS = re.compile(r'(?u)\b[^\W_]+\b')
# Common navigation, stop words and YouTube packaging. Not a dictionary of topics.
STOP = set('''the and for with from that this what when where why how are was were you your its
but not can will just into out has have had who whom whose they them their these those
about more less over under there here then than best top new official video videos watch
watched youtube youtu music song songs lyrics lyric audio live shorts short channel
featuring feat ft part episode ep trailer full hd 4k edit remix reaction review
ve bir bu şu için ile ama gibi daha çok az mı mi mu mü ne nasıl neden nerede hangi
olan olarak var yok ben sen biz siz onlar onun bunu şunu bunu gün bugün yeni resmi
izlediniz izledim izleme video müzik şarkı şarkısı sözleri klip bölüm canlı dinle
2025 2026 2024 english türkçe turkce türk turkish'''.split())


def day_from_text(text: str):
    for m in ISO.finditer(text):
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            pass
    for regex, english in ((ENG, True), (TR, False)):
        for m in regex.finditer(text):
            mo = MONTHS.get((m[1] if english else m[2]).casefold())
            if mo:
                try:
                    return date(int(m[3]), mo, int(m[2] if english else m[1]))
                except ValueError:
                    pass
    return None


def youtube_video_id(href):
    try:
        u = urlparse(href)
        host = (u.hostname or '').lower()
        if host in {'youtu.be', 'www.youtu.be'}:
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


def extract_google_query(href):
    try:
        u = urlparse(href)
        host = (u.hostname or '').lower()
        if not (host.startswith('google.') or '.google.' in host):
            return None
        if not u.path.startswith('/search'):
            return None
        return parse_qs(u.query).get('q', [None])[0]
    except ValueError:
        return None


def normalize(text):
    if not isinstance(text, str):
        return ''
    text = re.sub(r'\s+', ' ', text).strip().casefold()
    return text[:240]  # cap extremely long / anomalous inputs


def content_valid(text):
    """Conservative text-signal filter; one-word substantive searches may qualify."""
    if not text or len(text) < 3 or len(text) > 220:
        return False
    words = [w for w in WORDS.findall(text) if len(w) >= 3 and not w.isdigit() and w not in STOP]
    return len(words) >= 1 and len(''.join(words)) >= 4


@dataclass
class Event:
    source: str
    day: date
    key: str
    text: str


class ActivityParser(HTMLParser):
    """One top-level 'outer-cell' equals one Takeout event (same convention as V3 audit)."""
    def __init__(self, mode):
        super().__init__(convert_charrefs=True)
        self.mode = mode
        self.depth = 0
        self.parts = []
        self.links = []
        self.anchor = None
        self.anchor_parts = []
        self.events = []
        self.total = 0
        self.dated = 0
        self.window = 0
        self.with_candidate_text = 0
        self.usable_text = 0
        self.with_video_id = 0
        self.with_title = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'div':
            if self.depth:
                self.depth += 1
            elif 'outer-cell' in (a.get('class') or '').split():
                self.depth = 1
                self.parts, self.links = [], []
                self.anchor = None
                self.anchor_parts = []
        if self.depth and tag == 'a' and a.get('href'):
            self.anchor = a['href']
            self.anchor_parts = []

    def handle_data(self, text):
        if self.depth:
            self.parts.append(text)
            if self.anchor is not None:
                self.anchor_parts.append(text)

    def handle_endtag(self, tag):
        if tag == 'a' and self.depth and self.anchor is not None:
            self.links.append((self.anchor, ' '.join(self.anchor_parts)))
            self.anchor, self.anchor_parts = None, []
        if tag == 'div' and self.depth:
            self.depth -= 1
            if self.depth == 0:
                self.finish()

    def finish(self):
        self.total += 1
        d = day_from_text(' '.join(self.parts))
        if d:
            self.dated += 1
        if not d or not START <= d <= END:
            self.parts, self.links = [], []
            return
        self.window += 1
        if self.mode == 'search':
            for href, _ in self.links:
                query = extract_google_query(href)
                if query is None:
                    continue
                self.with_candidate_text += 1
                text = normalize(query)
                if content_valid(text):
                    self.usable_text += 1
                    self.events.append(Event('search', d, text, text))
                break
        elif self.mode == 'watch':
            for href, title in self.links:
                vid = youtube_video_id(href)
                if not vid:
                    continue
                self.with_video_id += 1
                text = normalize(title)
                if text:
                    self.with_title += 1
                if content_valid(text):
                    self.usable_text += 1
                    self.events.append(Event('watch', d, vid, text))
                break
        self.parts, self.links = [], []


def locate(root, segments, needle):
    folder = root.joinpath(*segments)
    if not folder.is_dir():
        return None
    matches = sorted(p for p in folder.iterdir() if p.is_file()
                     and p.suffix.lower() in ('.html', '.htm')
                     and needle.casefold() in p.stem.casefold())
    return matches[0] if matches else None


def parse_source(path, mode):
    parser = ActivityParser(mode)
    with path.open('r', encoding='utf-8-sig', errors='replace') as f:
        while True:
            chunk = f.read(1024*1024)
            if not chunk:
                break
            parser.feed(chunk)
    parser.close()
    return parser


def normalize_doc(row):
    # A video ID always represents the same video across multiple watch events.
    # Search documents group identical normalized query strings.
    return (row.source, row.key)


def model_and_evaluate(events, clusters, max_docs, seed):
    try:
        import numpy as np
        from scipy.sparse import hstack
        from sklearn.cluster import MiniBatchKMeans
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics import adjusted_rand_score, silhouette_score
        from sklearn.preprocessing import normalize as normalize_matrix
    except ImportError as exc:
        raise RuntimeError('MISSING_SCIKIT_LEARN') from exc

    # Unique content units, not repeated events, are used to learn the topics.
    unique = {}
    occurrences = Counter()
    for e in events:
        key = normalize_doc(e)
        if key not in unique:
            unique[key] = e.text
        occurrences[key] += 1
    keys = list(unique)
    texts = [unique[k] for k in keys]
    n_full = len(keys)
    if n_full < 100:
        return {'status': 'insufficient_distinct_texts', 'unique_documents': n_full}

    # For unusually large archives, sample unique units reproducibly and retain
    # only their events for time diagnostics. Never bias sample toward repeats.
    rng = random.Random(seed)
    if n_full > max_docs:
        keep = sorted(rng.sample(range(n_full), max_docs))
        keys = [keys[i] for i in keep]
        texts = [texts[i] for i in keep]
    n = len(keys)
    ids = {key:i for i,key in enumerate(keys)}
    selected_events = [(e.day, e.source, ids[normalize_doc(e)]) for e in events if normalize_doc(e) in ids]

    # Character n-grams allow related Turkish word forms to match without an
    # external, cloud-hosted embedding model; word n-grams add exact phrases.
    word = TfidfVectorizer(lowercase=False, analyzer='word', ngram_range=(1,2),
                           min_df=2, max_df=0.60, max_features=45000,
                           sublinear_tf=True, dtype=np.float32,
                           token_pattern=r'(?u)\b[^\W\d_][^\W_]*\b')
    char = TfidfVectorizer(lowercase=False, analyzer='char_wb', ngram_range=(3,4),
                           min_df=3, max_df=0.60, max_features=48000,
                           sublinear_tf=True, dtype=np.float32)
    # Ignore platform boilerplate and generic navigation tokens while retaining
    # potentially meaningful Turkish and English topic words.
    cleaned = [' '.join(w for w in WORDS.findall(t)
                        if (w not in STOP and not w.isdigit() and len(w) >= 2))
               for t in texts]
    try:
        a = word.fit_transform(cleaned)
    except ValueError:  # e.g. unrelated random strings with no shared word features
        a = None
    try:
        b = char.fit_transform(cleaned)
    except ValueError:
        b = None
    if a is None and b is None:
        return {'status':'no_shared_lexical_signal', 'unique_documents':n_full,
                'note':'Insufficient repeated textual patterns for topic clustering.'}
    parts = []
    if a is not None:
        parts.append(a * 0.75)
    if b is not None:
        parts.append(b * 0.25)
    X = normalize_matrix(hstack(parts, format='csr')) if len(parts)>1 else normalize_matrix(parts[0])
    has_signal = np.diff(X.indptr) > 0
    valid_idx = np.flatnonzero(has_signal)
    model_coverage = float(len(valid_idx)/n)
    if len(valid_idx) < 100:
        return {'status': 'insufficient_vector_signal', 'unique_documents':n_full,
                'modelable_doc_fraction':round(model_coverage,3)}
    Xv = X[valid_idx]
    labels = np.full(n, -1, dtype=np.int32)
    actual_k = min(clusters, max(8,len(valid_idx)//15))
    model = MiniBatchKMeans(n_clusters=actual_k, batch_size=2048, n_init=2,
                            max_iter=90, random_state=seed,
                            reassignment_ratio=0.01)
    labels[valid_idx] = model.fit_predict(Xv)

    # Cosine silhouette: include only a fixed reproducible subsample of documents.
    sample_n = min(900, len(valid_idx))
    sample = np.array(sorted(rng.sample(list(valid_idx), sample_n)), dtype=int)
    sample_labels = labels[sample]
    if len(set(int(x) for x in sample_labels)) > 1:
        try:
            silhouette = float(silhouette_score(X[sample], sample_labels, metric='cosine'))
        except ValueError:
            silhouette = None
    else:
        silhouette = None

    # Replicate same-K clustering with another seed. This quantifies algorithmic
    # stability rather than claims about semantic correctness.
    model2 = MiniBatchKMeans(n_clusters=actual_k, batch_size=2048, n_init=2,
                             max_iter=90, random_state=seed+17,
                             reassignment_ratio=0.01)
    labels2 = model2.fit_predict(Xv)
    agreement = float(adjusted_rand_score(labels[valid_idx], labels2))

    bucket = defaultdict(lambda: {'search_docs':set(), 'watch_docs':set(),
                                  'dates':set(), 'events':0, 'weeks':Counter(),
                                  'weekly_docs':defaultdict(set)})
    per_week_global = Counter()
    for d, source, i in selected_events:
        label = int(labels[i])
        if label < 0:
            continue
        grp = bucket[label]
        grp['events'] += 1
        grp['dates'].add(d)
        grp['search_docs' if source == 'search' else 'watch_docs'].add(i)
        week = d - timedelta(days=d.weekday())
        grp['weeks'][week] += 1
        grp['weekly_docs'][week].add(i)
        per_week_global[week] += 1

    # Coherence: observed cosine similarity of pairs assigned to the same topic
    # versus random pairs. No topic terms or individual items are disclosed.
    members = defaultdict(list)
    for i, c in enumerate(labels):
        if c >= 0:
            members[int(c)].append(i)
    qualifying = [v for v in members.values() if len(v) >= 3]
    rng2 = random.Random(seed+3)
    within = []
    cross_within = []
    for _ in range(1200):
        if not qualifying: break
        grp = rng2.choice(qualifying)
        i,j = rng2.sample(grp,2)
        val = float(X[i].multiply(X[j]).sum())
        within.append(val)
        if keys[i][0] != keys[j][0]:
            cross_within.append(val)
    random_pair = []
    for _ in range(1200):
        i, j = rng2.sample(list(valid_idx),2)
        random_pair.append(float(X[i].multiply(X[j]).sum()))
    mean_within = statistics.fmean(within) if within else 0.0
    mean_cross = statistics.fmean(cross_within) if cross_within else 0.0
    mean_random = statistics.fmean(random_pair) if random_pair else 0.0

    active_weeks = sorted(per_week_global)
    total_ev = sum(per_week_global.values())
    eligible = 0
    mixed = 0
    clustered_bursts = 0
    burst_topics = 0
    returning = 0
    strong_mixed = 0
    for topic, g in bucket.items():
        docs = len(g['search_docs'] | g['watch_docs'])
        if docs < 8 or len(g['dates']) < 8:
            continue
        eligible += 1
        mixed_topic = len(g['search_docs']) >= 3 and len(g['watch_docs']) >= 3
        if mixed_topic:
            mixed += 1
        overall_share = g['events']/max(1,total_ev)
        active = []
        for week in active_weeks:
            freq = g['weeks'][week]
            distinct = len(g['weekly_docs'][week])
            base = per_week_global[week]
            # Discovery bursts require both excess relative share and diversity,
            # preventing one repeatedly played video from looking like an interest.
            if freq >= 6 and distinct >= 3 and base >= 10 and (freq/base) >= 2.0*overall_share:
                active.append(week)
        if active:
            burst_topics += 1
            clustered_bursts += len(active)
            if mixed_topic: strong_mixed += 1
            # At least a 4-week gap between high-activity weeks to suggest a return.
            # A genuine return candidate needs an intervening quiet period;
            # merely being active four weeks apart is not enough.
            active_set = set(active)
            observed_week_set = set(active_weeks)
            has_return = False
            for early, late in zip(active, active[1:]):
                if (late - early).days < 28:
                    continue
                gap_weeks = [early + timedelta(days=7*k)
                             for k in range(1,(late-early).days//7)]
                if sum(x in observed_week_set and x not in active_set
                       for x in gap_weeks) >= 2:
                    has_return = True
                    break
            if has_return:
                returning += 1

    # Only a diagnostic heuristic, not a scientific pass/fail theorem.
    plausible = (len(bucket) >= 20 and eligible >= 15 and burst_topics >= 8
                 and mixed >= 8 and returning >= 3
                 and mean_within >= 0.12 and mean_cross >= 0.07
                 and agreement >= 0.20 and model_coverage >= 0.70)
    return {
        'status':'promising_lexical_feasibility' if plausible else 'mixed_or_weak_lexical_feasibility',
        'distinct_documents_all':n_full,
        'distinct_documents_modeled':n,
        'google_query_documents_modeled':sum(k[0]=='search' for k in keys),
        'youtube_video_documents_modeled':sum(k[0]=='watch' for k in keys),
        'events_with_content_in_window':len(events),
        'events_modeled':len(selected_events),
        'modelable_doc_fraction':round(model_coverage,3),
        'clusters_requested':clusters,
        'clusters_fitted':actual_k,
        'clusters_eligible_8_documents_and_8_days':eligible,
        'clusters_with_both_platforms_3_documents_each':mixed,
        'clusters_with_at_least_one_relative_burst_week':burst_topics,
        'relative_burst_weeks_detected':clustered_bursts,
        'clusters_with_bursts_separated_by_at_least_4_weeks':returning,
        'cross_platform_clusters_with_bursts':strong_mixed,
        'mean_same_cluster_cosine':round(mean_within,4),
        'mean_cross_platform_same_cluster_cosine':round(mean_cross,4),
        'mean_random_pair_cosine':round(mean_random,4),
        'same_cluster_similarity_vs_random':round(mean_within/max(1e-6,mean_random),2),
        'silhouette_cosine_sample_900':round(silhouette,4) if silhouette is not None else None,
        'same_k_two_seed_adjusted_rand_index':round(agreement,4),
        'notes':[
            'Word + character TF-IDF and MiniBatchKMeans are lexical similarity, not semantic embeddings.',
            'Cross-platform clusters can reflect common phrasing, not necessarily the same real-world topic.',
            'Burst weeks mean a >=2x share of all recorded activity, >=6 events and >=3 distinct content units.',
            'Return candidates are bursts >=4 weeks apart with at least 2 quiet observed weeks between them.',
            'Silhouette/stability/burst thresholds are exploratory screening diagnostics, not inferential tests.',
            'Neither topic keywords nor personal event records are saved or printed.',
            'Within-window activity may omit earlier first encounters due to incomplete historical retention.',
            'No topic evaluation has been verified by a human; topical coherence remains uncertain.'
        ]
    }


def safe_dir(out):
    # Prevent accidentally writing aggregate metadata into a git repo.
    p = out.resolve()
    for parent in (p, *p.parents):
        if (parent/'.git').exists():
            raise ValueError('Output is inside a Git repository; choose a private directory outside it.')
    p.mkdir(parents=True, exist_ok=True)
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--google', type=Path, default=Path(r'C:\Takeout\Takeout'))
    ap.add_argument('--out', type=Path, default=Path(r'C:\DSA210Private\obsession_feasibility_v1'))
    ap.add_argument('--clusters', type=int, default=80)
    ap.add_argument('--max-docs', type=int, default=40000)
    ap.add_argument('--seed', type=int, default=42)
    args = ap.parse_args()
    if not 15 <= args.clusters <= 250:
        ap.error('--clusters must be between 15 and 250')
    if args.max_docs < 2000:
        ap.error('--max-docs must be at least 2000')
    root = args.google
    if not root.is_dir():
        ap.error('Takeout directory not found; check --google')
    print('DSA210 OBSESSION FEASIBILITY V1 — LOCAL-ONLY, AGGREGATE RESULTS')
    print('No search terms, titles, video identifiers, URLs, or private messages are printed or saved.')
    sources = {
        'google_search': (['Etkinliğim','Arama'], 'Etkinliğim', 'search'),
        'youtube_watch': (['YouTube ve YouTube Music','geçmiş'], 'izleme geçmişi', 'watch'),
    }
    parsers = {}
    for name,(folder, needle, mode) in sources.items():
        path = locate(root, folder, needle)
        if path is None:
            print(name+': source not found')
            continue
        print('Reading '+name+' ...',flush=True)
        parsers[name] = parse_source(path,mode)
    if len(parsers) != 2:
        print('ERROR: both Google Search and YouTube watch HTML are required for this experiment.')
        return 2
    for name,p in parsers.items():
        print(f'{name}: total={p.total}, in_window={p.window}, content_candidates={p.with_candidate_text if p.mode=="search" else p.with_video_id}, usable_text_events={p.usable_text}')
    g,w=parsers['google_search'],parsers['youtube_watch']
    events=g.events+w.events
    print('Total usable text-bearing events:',len(events))
    print('Modeling unique text/video units, not repeated events ...',flush=True)
    try:
        result=model_and_evaluate(events,args.clusters,args.max_docs,args.seed)
    except RuntimeError as exc:
        if str(exc)=='MISSING_SCIKIT_LEARN':
            print('Missing required library. Install once using: py -m pip install scikit-learn')
            print('Then rerun the identical command. No exports are uploaded.')
            return 3
        raise
    # Avoid favorable labels when the available export text is too sparse, even
    # if a subset of recoverable text happens to cluster cleanly.
    if result.get('status') == 'promising_lexical_feasibility':
        if g.usable_text / max(1, g.window) < 0.25 or w.usable_text / max(1, w.window) < 0.60:
            result['status'] = 'mixed_or_weak_lexical_feasibility'
            result['low_text_coverage'] = True
    result['extraction']={
        'analysis_window':'2025-06-01 through 2026-11-30',
        'google_search_events_in_window':g.window,
        'google_search_query_url_events_in_window':g.with_candidate_text,
        'google_search_usable_text_events':g.usable_text,
        'google_search_usable_fraction':round(g.usable_text/max(1,g.window),4),
        'youtube_watch_events_in_window':w.window,
        'youtube_events_with_video_id':w.with_video_id,
        'youtube_events_with_anchor_title':w.with_title,
        'youtube_usable_title_events':w.usable_text,
        'youtube_usable_fraction':round(w.usable_text/max(1,w.window),4)
    }
    out=safe_dir(args.out)
    path=out/'lexical_topic_feasibility_AGGREGATES_ONLY.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    fields=(
        'status', 'distinct_documents_all','distinct_documents_modeled',
        'modelable_doc_fraction','clusters_fitted','clusters_eligible_8_documents_and_8_days',
        'clusters_with_both_platforms_3_documents_each',
        'clusters_with_at_least_one_relative_burst_week',
        'clusters_with_bursts_separated_by_at_least_4_weeks',
        'cross_platform_clusters_with_bursts', 'mean_same_cluster_cosine',
        'mean_cross_platform_same_cluster_cosine', 'mean_random_pair_cosine',
        'same_cluster_similarity_vs_random', 'silhouette_cosine_sample_900',
        'same_k_two_seed_adjusted_rand_index'
    )
    print('\nLEXICAL TOPIC GROUPING / LIFECYCLE FEASIBILITY')
    for key in fields:
        if key in result:
            print(f'  {key}: {result[key]}')
    print('\nPRIVATE aggregate-only summary saved under:',out)
    print('Send only the terminal output. Topic content never leaves your computer.')
    print('Note: "promising" is a heuristic feasibility signal, not semantic validation.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

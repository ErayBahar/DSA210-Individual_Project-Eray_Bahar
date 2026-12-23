#!/usr/bin/env python3
r"""DSA210 obsession feasibility V2: do interest bursts beat time-shuffled controls?

Use alongside dsa210_obsession_feasibility_v1.py in Downloads.

  py "$env:USERPROFILE\Downloads\dsa210_obsession_null_validation_v2.py" --google "C:\Takeout\Takeout"

Local only. Uses scikit-learn, numpy, scipy (already needed by V1). Prints
aggregate counts and permutation statistics only. Does not print, write, or
upload private search text, video titles/identifiers, topic labels, dates of
individual activity, or account details. Safe to inspect the aggregate JSON,
but do not commit it without reviewing privacy implications.

WARNING: These are exploratory diagnostics, not semantic ground truth and not
hypothesis tests of psychological obsessions. Re-running the same clustering
on personal records can produce weakly-separated lexical partitions.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import dsa210_obsession_feasibility_v1 as v1


def fit_topics(events, k: int, seed: int, max_docs: int):
    import numpy as np
    from scipy.sparse import hstack
    from sklearn.cluster import MiniBatchKMeans
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize as sparse_normalize

    unique = {}
    for e in events:
        unique.setdefault(v1.normalize_doc(e), e.text)
    keys = list(unique)
    if len(keys) < 100:
        raise ValueError('Too few distinct documents')
    # The V1 run modeled all 28,803 distinct documents. Retain that exact
    # analysis population rather than silently dropping hard examples.
    if len(keys) > max_docs:
        raise ValueError('Distinct documents exceed --max-docs; rerun with a larger cap')

    cleaned = [' '.join(w for w in v1.WORDS.findall(unique[key])
                        if w not in v1.STOP and not w.isdigit() and len(w) >= 2)
               for key in keys]
    word = TfidfVectorizer(lowercase=False, analyzer='word', ngram_range=(1, 2),
                           min_df=2, max_df=0.60, max_features=45000,
                           sublinear_tf=True, dtype=np.float32,
                           token_pattern=r'(?u)\b[^\W\d_][^\W_]*\b')
    char = TfidfVectorizer(lowercase=False, analyzer='char_wb', ngram_range=(3, 4),
                           min_df=3, max_df=0.60, max_features=48000,
                           sublinear_tf=True, dtype=np.float32)
    parts = []
    for transformer, weight in ((word, .75), (char, .25)):
        try:
            parts.append(transformer.fit_transform(cleaned) * weight)
        except ValueError:
            pass
    if not parts:
        raise ValueError('No modelable lexical features')
    X = sparse_normalize(hstack(parts, format='csr') if len(parts) == 2 else parts[0])
    valid = np.flatnonzero(np.diff(X.indptr) > 0)
    if len(valid) < 100:
        raise ValueError('Too few modelable texts')
    actual_k = min(k, max(8, len(valid) // 15))
    model = MiniBatchKMeans(n_clusters=actual_k, batch_size=2048, n_init=2,
                            max_iter=90, random_state=seed,
                            reassignment_ratio=0.01)
    labels = np.full(len(keys), -1, dtype=np.int32)
    labels[valid] = model.fit_predict(X[valid])

    lookup = {key: i for i, key in enumerate(keys)}
    # Each event's content is encoded only in RAM as a document index.
    selected = [(e.day, e.source, lookup[v1.normalize_doc(e)])
                for e in events if labels[lookup[v1.normalize_doc(e)]] >= 0]
    return np, labels, selected, actual_k, len(keys), len(valid)


def prepare(np, labels, events, k, ndocs):
    weeks = sorted({day - timedelta(days=day.weekday()) for day, _, _ in events})
    week_lookup = {w: i for i, w in enumerate(weeks)}
    docs = np.array([doc for _, _, doc in events], dtype=np.int32)
    wi = np.array([week_lookup[d - timedelta(days=d.weekday())] for d, _, _ in events], dtype=np.int32)
    src = np.array([0 if source == 'search' else 1 for _, source, _ in events], dtype=np.int8)
    # Day-level slots are fixed; the null shuffles which documents occupy them.
    months = np.array([d.year * 12 + d.month for d, _, _ in events], dtype=np.int32)
    days = np.array([d.toordinal() for d, _, _ in events], dtype=np.int32)
    group_month = defaultdict(list)
    group_source = defaultdict(list)
    for i in range(len(docs)):
        group_month[(int(months[i]), int(src[i]))].append(i)
        group_source[int(src[i])].append(i)
    group_month = [np.asarray(i, dtype=np.int32) for i in group_month.values() if len(i) > 1]
    group_source = [np.asarray(i, dtype=np.int32) for i in group_source.values() if len(i) > 1]
    actual_label = labels[docs]
    elig = []
    mixed = []
    for topic in range(k):
        mask = actual_label == topic
        selected_docs = docs[mask]
        if len(set(selected_docs.tolist())) < 8 or len(set(days[mask].tolist())) < 8:
            continue
        elig.append(topic)
        # At least 3 distinct search and 3 distinct video documents.
        sources = [len(set(docs[mask & (src == s)].tolist())) for s in (0, 1)]
        if min(sources) >= 3:
            mixed.append(topic)
    base_week = np.bincount(wi, minlength=len(weeks))
    count_by_topic = np.bincount(actual_label, minlength=k)
    total = len(docs)
    share = count_by_topic / max(1, total)
    return dict(weeks=weeks, docs=docs, wi=wi, src=src, days=days,
                month_groups=group_month, source_groups=group_source,
                eligible=np.array(elig, dtype=np.int32), mixed=np.array(mixed, dtype=np.int32),
                base_week=base_week, shares=share,
                k=k, ndocs=ndocs, labels=labels)


def metrics(np, state, doc_assignment):
    """Same week-burst/return definitions as V1; adds cross-platform coincidence."""
    k, ndocs = state['k'], state['ndocs']
    wi, src = state['wi'], state['src']
    topic = state['labels'][doc_assignment]
    wcount = len(state['weeks'])
    freq = np.bincount(wi * k + topic, minlength=wcount*k).reshape(wcount, k)
    # A repeated viewing cannot satisfy distinct-document diversity by itself.
    distinct_codes = np.unique(wi.astype(np.int64) * ndocs + doc_assignment)
    distinct_week = distinct_codes // ndocs
    distinct_doc = distinct_codes % ndocs
    distinct_topic = state['labels'][distinct_doc]
    diverse = np.bincount(distinct_week*k + distinct_topic,
                          minlength=wcount*k).reshape(wcount, k)
    base = state['base_week'][:, None]
    baseline = state['shares'][None, :]
    burst = ((freq >= 6) & (diverse >= 3) & (base >= 10) &
             (freq / np.maximum(base, 1) >= 2 * baseline))
    eligible = state['eligible']
    burst_topics = int(np.any(burst[:,eligible], axis=0).sum())
    burst_weeks = int(burst[:,eligible].sum())
    recurring = 0
    observed_week_indices = set(np.flatnonzero(state['base_week'] > 0).tolist())
    for topic_id in eligible:
        indexes = np.flatnonzero(burst[:,topic_id])
        has_return = False
        for early, late in zip(indexes[:-1],indexes[1:]):
            if (state['weeks'][late] - state['weeks'][early]).days < 28:
                continue
            # At least two *observed* quiet weeks between two burst weeks.
            quiet = sum(j in observed_week_indices and not burst[j,topic_id]
                        for j in range(int(early)+1, int(late)))
            if quiet >= 2:
                has_return = True
                break
        recurring += int(has_return)

    s = np.bincount((wi[src == 0]*k + topic[src == 0]),
                    minlength=wcount*k).reshape(wcount, k)
    w = np.bincount((wi[src == 1]*k + topic[src == 1]),
                    minlength=wcount*k).reshape(wcount, k)
    together = (s >= 2) & (w >= 2)
    mixed = state['mixed']
    return {
        'topics_with_bursts':burst_topics,
        'total_burst_weeks':burst_weeks,
        'topics_with_returns':recurring,
        'cross_platform_same_week_topics':int(np.any(together[:,mixed],axis=0).sum()),
        'cross_platform_same_week_cells':int(together[:,mixed].sum()),
    }


def permute(np, docs, rng, groups):
    moved = docs.copy()
    for indexes in groups:
        moved[indexes] = docs[indexes[rng.permutation(len(indexes))]]
    return moved


def evaluate_null(np, state, kind, n, rng):
    fields = None
    results = defaultdict(list)
    groups = state['month_groups'] if kind == 'within_month_and_platform' else state['source_groups']
    for iteration in range(n):
        randomized = permute(np, state['docs'], rng, groups)
        values = metrics(np, state, randomized)
        for name, count in values.items():
            results[name].append(count)
        if (iteration + 1) % 25 == 0:
            print(f'  {kind}: completed {iteration+1}/{n} randomizations', flush=True)
    return results


def comparison(np, observed, samples):
    report = {}
    for name, actual in observed.items():
        vals = np.asarray(samples[name])
        report[name] = {
            'observed':int(actual),
            'null_mean':round(float(np.mean(vals)),2),
            'null_95pct_interval':[round(float(x),2) for x in np.quantile(vals,[.025,.975])],
            'empirical_upper_tail_p':round(float((1 + np.count_nonzero(vals >= actual))/(len(vals)+1)),4),
            'empirical_lower_tail_p':round(float((1 + np.count_nonzero(vals <= actual))/(len(vals)+1)),4)
        }
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--google',type=Path,default=Path(r'C:\Takeout\Takeout'))
    ap.add_argument('--out',type=Path,default=Path(r'C:\DSA210Private\obsession_null_validation_v2'))
    ap.add_argument('--clusters',type=int,default=80)
    ap.add_argument('--permutations',type=int,default=99)
    ap.add_argument('--seed',type=int,default=42)
    ap.add_argument('--max-docs',type=int,default=40000)
    args = ap.parse_args()
    if args.permutations < 19 or args.permutations > 499:
        ap.error('--permutations must be between 19 and 499')
    if args.clusters < 15 or args.clusters > 250:
        ap.error('--clusters must be between 15 and 250')
    if not args.google.is_dir():
        ap.error('Google Takeout folder not found; check --google')

    print('DSA210 OBSESSION V2 — TIME-SHUFFLED NULL VALIDATION')
    print('Local-only. No terms, titles, individual records, or IDs printed or saved.')
    paths = [(('Etkinliğim','Arama'),'Etkinliğim','search'),
             (('YouTube ve YouTube Music','geçmiş'),'izleme geçmişi','watch')]
    events=[]
    for parts,needle,mode in paths:
        path=v1.locate(args.google,list(parts),needle)
        if path is None:
            ap.error('Expected Google Search or YouTube watch HTML not found')
        print('Reading '+ ('Google Search' if mode=='search' else 'YouTube watches')+' ...',flush=True)
        parsed=v1.parse_source(path,mode)
        events.extend(parsed.events)
    print('Usable text-bearing events:',len(events))
    try:
        np,labels,sel,k,ndocs,nvalid=fit_topics(events,args.clusters,args.seed,args.max_docs)
    except ImportError:
        ap.error('Install missing dependencies using py -m pip install scikit-learn')
    except ValueError as e:
        ap.error(str(e))
    state=prepare(np,labels,sel,k,ndocs)
    observed=metrics(np,state,state['docs'])
    print('Fitted topics:',k,'| Eligible topics:',len(state['eligible']),
          '| Cross-platform eligible:',len(state['mixed']))
    print('Observed temporal diagnostics:')
    for key,value in observed.items():print('  '+key+':',value)

    rng=np.random.default_rng(args.seed+2027)
    nulls={}
    for mode in ('within_month_and_platform','across_all_dates_within_platform'):
        samples=evaluate_null(np,state,mode,args.permutations,rng)
        nulls[mode]=comparison(np,observed,samples)
        print('\nNULL MODEL:',mode)
        for key in ('topics_with_bursts','total_burst_weeks','topics_with_returns',
                    'cross_platform_same_week_cells'):
            x=nulls[mode][key]
            print(f'  {key}: actual={x["observed"]}; null_mean={x["null_mean"]}; '
                  f'null_95%={x["null_95pct_interval"]}; upper_tail_p={x["empirical_upper_tail_p"]:.4f}')

    report={'test':'Temporal permutation feasibility, exploratory','period':'2025-06-01 to 2026-11-30',
            'distinct_documents':ndocs,'modelable_docs':nvalid,
            'modeled_events':len(sel),'clusters':k,
            'eligible_clusters':len(state['eligible']),
            'cross_platform_eligible_clusters':len(state['mixed']),
            'permutations_per_null':args.permutations,
            'observed':observed,'nulls':nulls,
            'limitations':[
                'Topic clusters are lexical, not human or semantically validated.',
                'K=80 was selected in the initial feasibility test; other K require robustness checks.',
                'Same-week activity does not establish that searches caused video discovery.',
                'Within-month shuffling preserves month, platform, each-day event totals, and document frequencies within a month.',
                'Full-period shuffling preserves source and each-day event totals but not monthly topic concentration.',
                'Permutation p-values are exploratory for multiple, post-hoc diagnostics and do not establish psychological obsession.',
                'Return candidates are only burst-separated quiet weeks; not confirmation of disengagement or emotional fixation.',
                'Google Takeout may be incomplete and title/query semantics can be noisy.'
            ]}
    out=v1.safe_dir(args.out)
    path=out/'obsession_null_diagnostics_AGGREGATE_ONLY.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('\nAggregate-only diagnostics saved in private directory:',out)
    print('Send the aggregate terminal output, not raw queries or videos.')


if __name__=='__main__':
    main()

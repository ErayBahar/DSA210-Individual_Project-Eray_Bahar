#!/usr/bin/env python3
r"""DSA210: topic-count, burst-threshold and lexical-anchor sensitivity (private).

Requires these files together (e.g. in Downloads):
  dsa210_obsession_feasibility_v1.py
  dsa210_obsession_null_validation_v2.py
  dsa210_obsession_sensitivity_v3.py

Run on Windows:
  py "$env:USERPROFILE\Downloads\dsa210_obsession_sensitivity_v3.py" --google "C:\Takeout\Takeout"

Reads historical Google Search and YouTube watch HTML from the user's own machine.
No networking, external LLMs, manual labeling, or raw data export. Only aggregate
numbers are printed and saved privately. No query, title, video ID or cluster
label is ever printed or persisted.

This is a pre-specified sensitivity analysis of EXPLORATORY results. Permutation
p values are NOT independent confirmation and the method does NOT measure a
clinical/psychological obsession. See output limitations.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import timedelta
import json
import math
from pathlib import Path
import statistics

import dsa210_obsession_feasibility_v1 as v1
import dsa210_obsession_null_validation_v2 as v2


def count_bursts(np, state, assigned_docs, relative_threshold=2.0):
    """V2 event/unique-document burst definition, varying only relative threshold."""
    k, ndocs = state['k'], state['ndocs']
    wi = state['wi']
    labels = state['labels'][assigned_docs]
    wcount = len(state['weeks'])
    counts = np.bincount(wi*k + labels, minlength=wcount*k).reshape(wcount,k)
    unique_codes = np.unique(wi.astype(np.int64)*ndocs + assigned_docs)
    unique_weeks = unique_codes // ndocs
    unique_docs = unique_codes % ndocs
    unique_topics = state['labels'][unique_docs]
    diverse = np.bincount(unique_weeks*k + unique_topics,
                          minlength=wcount*k).reshape(wcount,k)
    eligible = state['eligible']
    flagged = ((counts >= 6) & (diverse >= 3) &
               (state['base_week'][:,None] >= 10) &
               (counts / np.maximum(state['base_week'][:,None],1) >=
                relative_threshold*state['shares'][None,:]))
    n_burst_weeks = int(flagged[:,eligible].sum())
    n_burst_topics = int(np.any(flagged[:,eligible],axis=0).sum())
    active_weeks = set(np.flatnonzero(state['base_week'] > 0).tolist())
    n_returns = 0
    for topic in eligible:
        weeks = np.flatnonzero(flagged[:,topic])
        for a,b in zip(weeks[:-1],weeks[1:]):
            if (state['weeks'][b]-state['weeks'][a]).days < 28:
                continue
            quiet = sum(w in active_weeks and not flagged[w,topic] for w in range(int(a)+1,int(b)))
            if quiet >= 2:
                n_returns += 1
                break
    return {
        'topics_with_bursts':n_burst_topics,
        'total_burst_weeks':n_burst_weeks,
        'topics_with_returns':n_returns,
    }


def token_anchors(labels, events, eligible_ids):
    """Lexical labelability proxy; words used in RAM only, never output.

    A distinctive cluster anchor must appear in >=35% of documents, >=4 docs,
    and >=5x as often as its frequency in the complete document collection.
    This is NOT independent evidence of true semantic topics, because clustering
    itself was performed on related lexical features.
    """
    distinct={}
    for e in events:
        distinct.setdefault(v1.normalize_doc(e),e.text)
    keys = list(distinct)
    if len(keys) != len(labels):
        raise RuntimeError('Document index mismatch between feasibility and V2 fits')
    n=len(keys)
    token_sets=[]
    df=Counter()
    for key in keys:
        toks={w for w in v1.WORDS.findall(distinct[key])
              if len(w)>=3 and w not in v1.STOP and not w.isdigit()}
        token_sets.append(toks)
        df.update(toks)
    groups=defaultdict(list)
    for idx,lab in enumerate(labels):
        if lab>=0:
            groups[int(lab)].append(idx)
    has_distinctive=0
    has_cross_platform_anchor=0
    coverages=[]
    for topic in eligible_ids:
        members=groups.get(int(topic),[])
        if not members: continue
        cnt=Counter()
        for idx in members: cnt.update(token_sets[idx])
        size=len(members)
        qualifying=[]
        for tok,freq in cnt.items():
            coverage=freq/size
            lift=coverage / (df[tok]/max(1,n))
            if freq>=4 and coverage>=0.35 and lift>=5:
                qualifying.append((coverage, tok))
        if not qualifying: continue
        has_distinctive+=1
        coverage,anchor=max(qualifying)
        coverages.append(coverage)
        platforms={source:sum(anchor in token_sets[i] and keys[i][0]==source
                              for i in members)
                   for source in ('search','watch')}
        if min(platforms.values())>=2:
            has_cross_platform_anchor+=1
    return {
        'eligible_topics':len(eligible_ids),
        'topics_with_distinctive_lexical_anchor':has_distinctive,
        'topics_with_anchor_present_in_both_platforms':has_cross_platform_anchor,
        'median_anchor_document_fraction':round(statistics.median(coverages),3) if coverages else None,
        'definition':'Anchor in >=4 documents and >=35% of topic documents, with >=5x global prevalence. Lexical heuristic, not semantic validation.',
    }


def summarize(np, observed, null_samples):
    summary={}
    for metric,actual in observed.items():
        values=np.asarray([v[metric] for v in null_samples],dtype=np.float64)
        mean=float(values.mean())
        summary[metric]={
            'actual':int(actual),
            'null_mean':round(mean,2),
            'null_interval_95':[round(float(v),2) for v in np.quantile(values,[0.025,0.975])],
            'excess_over_null':round(int(actual)-mean,2),
            'empirical_upper_p':round(float((1+np.count_nonzero(values>=actual))/(len(values)+1)),4),
            'empirical_lower_p':round(float((1+np.count_nonzero(values<=actual))/(len(values)+1)),4),
        }
    return summary


def parse_events(root):
    specs=((('Etkinliğim','Arama'),'Etkinliğim','search'),
           (('YouTube ve YouTube Music','geçmiş'),'izleme geçmişi','watch'))
    all_events=[]
    counts={}
    for dirs,needle,mode in specs:
        path=v1.locate(root,list(dirs),needle)
        if path is None:
            raise FileNotFoundError(f'Missing Google Takeout {mode} source. Check --google folder.')
        print(f'Reading {mode} history ...',flush=True)
        parser=v1.parse_source(path,mode)
        counts[mode]={'total':parser.total,'in_window':parser.window,
                      'usable_text_events':len(parser.events)}
        all_events.extend(parser.events)
    return all_events,counts


def run(args):
    try:
        import numpy as np
    except ImportError as e:
        raise SystemExit('Missing dependency: py -m pip install scikit-learn') from e
    if not args.google.is_dir():
        raise SystemExit('ERROR: --google directory does not exist')
    if len(set(args.k))!=len(args.k) or any(k<15 or k>200 for k in args.k):
        raise SystemExit('ERROR: --k must contain unique values between 15 and 200')
    if not 19 <= args.permutations <= 499:
        raise SystemExit('ERROR: --permutations must be in [19,499]')
    if args.max_docs < 100:
        raise SystemExit('ERROR: --max-docs must be >=100')

    print('DSA210 ANATOMY OF AN OBSESSION — SENSITIVITY V3')
    print('Offline and aggregate-only; no queries, video titles, IDs, or message content printed/saved.')
    events,coverage=parse_events(args.google)
    print('Usable text-bearing events:',len(events))
    print('Primary window: 2025-06-01 through 2026-11-30')
    print('Topic counts tested:',', '.join(map(str,args.k)),
          '| within-month permutations per setting:',args.permutations)
    all_reports={}
    for k in args.k:
        print(f'\nFitting lexical model K={k} ...',flush=True)
        try:
            np,labels,selected,actual_k,ndocs,nvalid=v2.fit_topics(events,k,args.seed,args.max_docs)
        except ImportError as e:
            raise SystemExit('Missing dependency: py -m pip install scikit-learn') from e
        state=v2.prepare(np,labels,selected,actual_k,ndocs)
        observed=v2.metrics(np,state,state['docs'])
        anchor=token_anchors(labels,events,state['eligible'])
        rng=np.random.default_rng(args.seed+2027+k)
        null=[]
        thresholds={1.5:[],2.0:[],2.5:[]}
        threshold_observed={ratio:count_bursts(np,state,state['docs'],ratio)
                            for ratio in thresholds}
        for i in range(args.permutations):
            randomized=v2.permute(np,state['docs'],rng,state['month_groups'])
            null.append(v2.metrics(np,state,randomized))
            if k==80:
                for ratio in thresholds:
                    thresholds[ratio].append(count_bursts(np,state,randomized,ratio))
            if (i+1)%25==0:
                print(f'  K={k} time-shuffles: {i+1}/{args.permutations}',flush=True)
        result=summarize(np,observed,null)
        print(f'  Eligible clusters: {len(state["eligible"])}; with both platforms: {len(state["mixed"])}')
        print('  Lexical anchor clusters:',anchor['topics_with_distinctive_lexical_anchor'],
              '/',anchor['eligible_topics'],
              '| cross-platform anchors:',anchor['topics_with_anchor_present_in_both_platforms'])
        for metric in ('total_burst_weeks','topics_with_returns','topics_with_bursts',
                       'cross_platform_same_week_cells'):
            row=result[metric]
            print(f'  {metric}: actual={row["actual"]}, null_mean={row["null_mean"]}, '
                  f'upper_p={row["empirical_upper_p"]:.4f}, lower_p={row["empirical_lower_p"]:.4f}')
        item={'k':k,'distinct_documents':ndocs,'modelable_documents':nvalid,
              'events_used':len(selected),'eligible_clusters':len(state['eligible']),
              'cross_platform_eligible_clusters':len(state['mixed']),
              'lexical_anchor_proxy':anchor,'within_month_null':result}
        if k==80:
            item['burst_ratio_sensitivity']={}
            print('  Relative burst threshold sensitivity (K=80):')
            for ratio in (1.5,2.0,2.5):
                row=summarize(np,threshold_observed[ratio],thresholds[ratio])
                item['burst_ratio_sensitivity'][str(ratio)]=row
                y=row['total_burst_weeks']
                z=row['topics_with_returns']
                print(f'    {ratio:.1f}x: burst_weeks={y["actual"]} vs null={y["null_mean"]}; '
                      f'return_topics={z["actual"]} vs null={z["null_mean"]}; '
                      f'upper_p_bursts={y["empirical_upper_p"]:.4f}; '
                      f'upper_p_returns={z["empirical_upper_p"]:.4f}')
        all_reports[str(k)]=item
    report={
        'study':'The Anatomy of an Obsession',
        'scope':'exploratory methodology/robustness; topic grouping is lexical only',
        'analysis_window':'2025-06-01..2026-11-30',
        'input_coverage':coverage,
        'parameters':{'topic_counts':args.k,'permutations_per_model':args.permutations,
                      'seed':args.seed,'burst_count_min':6,'unique_documents_per_burst_min':3,
                      'global_events_per_week_min':10,'baseline_relative_excess':2.0,
                      'burst_thresholds_examined_at_k80':[1.5,2.0,2.5],
                      'return_gap_days_min':28,'observed_quiet_weeks_min':2},
        'results':all_reports,
        'limitations':[
            'No psychological diagnosis: a burst is an operational activity event concentration.',
            'Lexical anchors are derived from the same text used to cluster and cannot validate real-world topic semantics independently.',
            'Weak prior silhouette score means some topic clusters may mix unrelated subjects.',
            'The number of clusters and thresholds were inspected after feasibility results; p values are exploratory and affected by specification searching.',
            'Within-month randomization preserves date/platform activity totals and monthly document counts, but not all temporal dependence or app-history missingness.',
            'Per-setting p values have minimum resolution 1/(permutations+1). Multiple settings/metrics do not constitute independent tests.',
            'Cross-platform same-week events may be LESS frequent than random; test the lower tail, never equate overlap with a causal transfer.',
            'Private Google history is incomplete relative to all offline interests; export timestamps/timezones can create mismatches.',
            'Raw texts, titles, identifiers and exact topic-to-time associations must remain private.'
        ],
    }
    out=v1.safe_dir(args.out)
    filename=out/'obsession_sensitivity_aggregate_PRIVATE.json'
    filename.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('\nResults saved privately. Do NOT upload any raw or per-topic history to GitHub.')
    print('Send just the terminal output for interpretation and selecting the final modeling configuration.')


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--google',type=Path,default=Path(r'C:\Takeout\Takeout'))
    p.add_argument('--out',type=Path,default=Path(r'C:\DSA210Private\obsession_sensitivity_v3'))
    p.add_argument('--k',type=int,nargs='+',default=[40,80,120],help='topic count alternatives')
    p.add_argument('--permutations',type=int,default=99)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--max-docs',type=int,default=40000)
    run(p.parse_args())


if __name__=='__main__':
    main()

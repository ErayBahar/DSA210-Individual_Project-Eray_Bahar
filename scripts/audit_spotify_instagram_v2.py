#!/usr/bin/env python3
"""Follow-up privacy-preserving audit of Spotify and Instagram personal exports.

Usage:
    py audit_spotify_instagram_v2.py C:\\DSA210Exports

Requires audit_spotify_instagram.py in the same folder (the previous audit).
Reads archives in-place. Prints aggregates, never names, tracks, URLs, messages, paths,
IDs, or other individual records. Writes no files and makes no network calls.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

try:
    from audit_spotify_instagram import (classify, find_record_list, record_date,
                                         MAX_UNCOMPRESSED_FILE)
except ImportError as exc:
    raise SystemExit('Please put audit_spotify_instagram_v2.py next to the original '
                     'audit_spotify_instagram.py in Downloads.') from exc

START = '2025-06-01'
END = '2026-11-30'


def category_fixed(name: str, archive: str):
    platform, group = classify(name, archive)
    if platform != 'Instagram':
        return platform, group
    low = name.replace('\\', '/').lower()
    parts = low.split('/')
    basename = parts[-1]
    # The first audit used 'story' in filename, which also matches 'hiSTORY'.
    # Only accept explicit story/stories directory or filename tokens here.
    story_words = {'story', 'stories'}
    story_file = (basename.startswith('stories.') or basename.startswith('stories_')
                  or basename.startswith('story.') or basename.startswith('story_'))
    if group == 'Stories metadata' and not (story_words.intersection(parts) or story_file):
        group = 'Other account/activity history'
    return platform, group


def parse_records(blob: bytes, filename: str):
    if filename.lower().endswith('.json'):
        root = json.loads(blob.decode('utf-8-sig'))
        return find_record_list(root)
    if filename.lower().endswith('.csv'):
        return list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig', errors='replace'))))
    return []


def is_true(value):
    return value is True or (isinstance(value, str) and value.lower() == 'true')


def is_false(value):
    return value is False or (isinstance(value, str) and value.lower() == 'false')


def bucket():
    return {'files': 0, 'n': 0, 'dated': 0, 'first': None, 'last': None,
            'window': 0, 'days': set(), 'months': Counter(), 'years': Counter()}


def main():
    ap = argparse.ArgumentParser(description='Local Spotify+Instagram quality audit (aggregate only)')
    ap.add_argument('folder', help='Directory containing original Spotify and Instagram ZIP archives')
    args = ap.parse_args()
    folder = Path(args.folder).expanduser()
    if not folder.is_dir():
        ap.error('Folder not found')
    zips = sorted(folder.rglob('*.zip'))
    if not zips:
        ap.error('No ZIP files found; please put the two original export ZIPs in this folder')

    categories = defaultdict(bucket)
    spotify = Counter()
    spotify_months = Counter()
    spotify_years = Counter()
    spotify_days = set()
    spotify_tracks = set()
    spotify_artists = set()
    spotify_window_tracks = set()
    spotify_fingerprints = set()
    spotify_possible_duplicate_events = 0
    spotify_ms_window = 0
    instagram_message_files = 0
    ig_message_senders = set()
    ig_message_shared = 0
    ig_message_content = 0
    ig_message_reactions = 0
    ig_message_days = set()
    errors = Counter()

    for zip_path in zips:
        try:
            with zipfile.ZipFile(zip_path) as zf:
                for info in zf.infolist():
                    if info.is_dir() or Path(info.filename).suffix.lower() not in ('.json', '.csv'):
                        continue
                    if info.file_size > MAX_UNCOMPRESSED_FILE:
                        errors['too_large_to_parse'] += 1
                        continue
                    platform, group = category_fixed(info.filename, zip_path.name)
                    if platform not in ('Spotify', 'Instagram'):
                        errors['unclassified_files'] += 1
                        continue
                    try:
                        records = parse_records(zf.read(info), info.filename)
                    except (UnicodeError, ValueError, MemoryError, json.JSONDecodeError, csv.Error):
                        errors['parse_failures'] += 1
                        continue
                    b = categories[(platform, group)]
                    b['files'] += 1
                    if platform == 'Instagram' and group == 'Messages (metadata only)' and records:
                        instagram_message_files += 1
                    for r in records:
                        if not isinstance(r, dict):
                            continue
                        b['n'] += 1
                        d = record_date(r)
                        if d:
                            b['dated'] += 1
                            b['first'] = d if b['first'] is None or d < b['first'] else b['first']
                            b['last'] = d if b['last'] is None or d > b['last'] else b['last']
                            b['months'][d[:7]] += 1
                            b['years'][d[:4]] += 1
                            if START <= d <= END:
                                b['window'] += 1
                                b['days'].add(d)
                        if platform == 'Spotify' and group == 'Listening history':
                            spotify['all'] += 1
                            if d:
                                spotify_months[d[:7]] += 1
                                spotify_years[d[:4]] += 1
                                spotify_days.add(d)
                            ms = r.get('ms_played', r.get('msPlayed'))
                            try:
                                ms = int(float(ms))
                                if ms < 0: raise ValueError()
                            except (ValueError, TypeError, OverflowError):
                                ms = None
                            if ms is None:
                                spotify['missing_duration'] += 1
                            elif ms == 0:
                                spotify['zero_duration'] += 1
                            elif ms < 30000:
                                spotify['under_30s'] += 1
                            else:
                                spotify['at_least_30s'] += 1
                            skip = r.get('skipped')
                            if is_true(skip): spotify['skipped_true'] += 1
                            elif is_false(skip): spotify['skipped_false'] += 1
                            else: spotify['skip_unknown'] += 1
                            uri = r.get('spotify_track_uri')
                            artist = r.get('master_metadata_album_artist_name')
                            if uri: spotify_tracks.add(uri)
                            if artist: spotify_artists.add(artist)
                            if START <= (d or '') <= END:
                                spotify['in_window'] += 1
                                if uri: spotify_window_tracks.add(uri)
                                if ms is not None: spotify_ms_window += ms
                            # Used only as a *possible* duplicate indicator; no values printed.
                            fingerprint = (r.get('ts', r.get('endTime')), uri,
                                           ms, r.get('reason_end'))
                            if fingerprint in spotify_fingerprints:
                                spotify_possible_duplicate_events += 1
                            spotify_fingerprints.add(fingerprint)
                        if platform == 'Instagram' and group == 'Messages (metadata only)':
                            if r.get('sender_name'): ig_message_senders.add(r['sender_name'])
                            if r.get('share'): ig_message_shared += 1
                            if r.get('content'): ig_message_content += 1
                            if r.get('reactions'): ig_message_reactions += 1
                            if d: ig_message_days.add(d)
        except (OSError, zipfile.BadZipFile, RuntimeError):
            errors['bad_or_unreadable_archives'] += 1

    print('DSA210 SPOTIFY + INSTAGRAM — TARGETED QUALITY AUDIT V2')
    print('Local-only. Aggregate counts/dates; no personal content, IDs, titles, paths or messages shown.\n')
    print('SPOTIFY LISTENING')
    print(f'  Events: {spotify["all"]}; in June 2025–Nov 2026: {spotify["in_window"]}')
    print(f'  Distinct active dates (all years): {len(spotify_days)}')
    print(f'  Duration: >=30s {spotify["at_least_30s"]}; 1–29s {spotify["under_30s"]}; '
          f'0ms {spotify["zero_duration"]}; missing/invalid {spotify["missing_duration"]}')
    print(f'  Skipped flag: true {spotify["skipped_true"]}; false {spotify["skipped_false"]}; '
          f'unknown {spotify["skip_unknown"]}')
    print(f'  Unique track IDs (all years): {len(spotify_tracks)}; artists: {len(spotify_artists)}')
    print(f'  Unique track IDs (main window): {len(spotify_window_tracks)}')
    print(f'  Listening hours (main window, based on ms_played): {spotify_ms_window / 3_600_000:.1f}')
    print(f'  Possible identical-event fingerprints: {spotify_possible_duplicate_events} '
          '(not automatically dropped)')
    print('  By year: '+(', '.join(f'{k}: {v}' for k, v in sorted(spotify_years.items())) or 'none'))
    print('  Monthly events (2025-06 through 2026-12):')
    for month in sorted(spotify_months):
        if '2025-06' <= month <= '2026-12':
            print(f'    {month}: {spotify_months[month]}')

    print('\nINSTAGRAM CATEGORY QUALITY')
    for (platform, group), b in sorted(categories.items()):
        if platform != 'Instagram' or b['n'] == 0:
            continue
        print(f'  {group}: files={b["files"]}, candidate_records={b["n"]}, '
              f'dated={b["dated"]}, active_days_in_main_window={len(b["days"])}, '
              f'main_window_records={b["window"]}, period={b["first"] or "n/a"}..{b["last"] or "n/a"}')
    b=categories.get(('Instagram','Messages (metadata only)'),bucket())
    print('  Message detail: distinct sender labels (not identities): '
          f'{len(ig_message_senders)}; content-present records: {ig_message_content}; '
          f'share-present: {ig_message_shared}; reactions-present: {ig_message_reactions}; '
          f'message-bearing structured files: {instagram_message_files}')
    print('  Instagram months for messages and likes (last 18 months):')
    messages=categories.get(('Instagram','Messages (metadata only)'),bucket())['months']
    likes=categories.get(('Instagram','Likes'),bucket())['months']
    for month in sorted(set(messages)|set(likes)):
        if '2025-06' <= month <= '2026-12':
            print(f'    {month}: messages {messages[month]}, likes {likes[month]}')
    if errors:
        print('\nPARSER NOTES: '+', '.join(f'{k}={v}' for k,v in sorted(errors.items())))
    print('\nInterpretation: counts are detectable records, not verified actual stories/posts; '
          'a file named activity_history is NOT automatically classified as story content. '
          'Date coverage may reflect export settings, retention, or usage.')
    print('No data written or uploaded.')


if __name__ == '__main__':
    main()

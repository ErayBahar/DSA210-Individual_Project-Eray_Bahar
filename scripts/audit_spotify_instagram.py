#!/usr/bin/env python3
"""Privacy-preserving aggregate audit for personal Spotify/Instagram Takeout exports.

No networking, no data extraction to disk, and no messages, names, URLs, titles,
file paths, IDs, or transactions are printed or persisted.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_FORMATS = {'.json', '.csv'}
MAX_UNCOMPRESSED_FILE = 320 * 1024 * 1024  # guard against accidental huge allocations
FEATURE_KEYS = {
    'ts', 'ms_played', 'skipped', 'shuffle', 'platform', 'reason_start', 'reason_end',
    'offline', 'incognito_mode', 'master_metadata_track_name',
    'master_metadata_album_artist_name', 'master_metadata_album_album_name',
    'spotify_track_uri', 'spotify_episode_uri', 'episode_name', 'endTime',
    'timestamp', 'timestamp_ms', 'creation_timestamp', 'created_at', 'date',
    'sender_name', 'content', 'reactions', 'share', 'string_list_data',
    'string_map_data', 'href', 'title', 'uri', 'media', 'messages', 'name',
    'itemName', 'artistName', 'trackName', 'msPlayed', 'dateAdded',
}
DATE_KEYS = ('ts', 'timestamp', 'timestamp_ms', 'creation_timestamp',
             'created_at', 'date', 'endTime', 'played_at', 'startTime', 'time')


def date_of(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            n = float(value)
            if n > 1e12:
                n /= 1000
            if not 1.2e9 <= n <= 1.9e9:
                return None
            return datetime.fromtimestamp(n, tz=timezone.utc).date().isoformat()
        if isinstance(value, str):
            s = value.strip().replace('Z', '+00:00')
            if s.isdigit():
                return date_of(int(s))
            if len(s) >= 10 and s[4] == '-' and s[7] == '-':
                d = datetime.fromisoformat(s).date()
                if 2008 <= d.year <= 2030:
                    return d.isoformat()
            for fmt in ('%Y-%m-%d %H:%M', '%b %d, %Y, %I:%M:%S %p',
                        '%Y-%m-%d %H:%M:%S'):
                try:
                    return datetime.strptime(s, fmt).date().isoformat()
                except ValueError:
                    pass
    except (OverflowError, OSError, ValueError, TypeError):
        return None
    return None


def record_date(record):
    for k in DATE_KEYS:
        if k in record:
            val = date_of(record[k])
            if val:
                return val
    for container in ('string_list_data', 'string_map_data'):
        child = record.get(container)
        if isinstance(child, list):
            for x in child[:3]:
                if isinstance(x, dict):
                    val = record_date(x)
                    if val:
                        return val
        if isinstance(child, dict):
            for x in list(child.values())[:3]:
                if isinstance(x, dict):
                    val = record_date(x)
                    if val:
                        return val
    return None


def find_record_list(obj):
    """Pick largest dict-record collection within first three nesting levels."""
    if isinstance(obj, dict) and isinstance(obj.get("messages"), list):
        messages = obj["messages"]
        if messages and isinstance(messages[0], dict):
            return messages
    best = []
    def walk(node, depth):
        nonlocal best
        if depth > 3:
            return
        if isinstance(node, list):
            if node and isinstance(node[0], dict):
                if len(node) > len(best):
                    best = node
                # A message list is usually the terminal useful record level.
                if len(node) > 2:
                    return
            if len(node) <= 3:
                for item in node:
                    if isinstance(item, dict):
                        walk(item, depth + 1)
        elif isinstance(node, dict):
            for v in node.values():
                if isinstance(v, (list, dict)):
                    walk(v, depth + 1)
    walk(obj, 0)
    if best:
        return best
    if isinstance(obj, dict) and any(k in obj for k in FEATURE_KEYS):
        return [obj]
    return []


def classify(name, archive):
    n = name.lower().replace('\\', '/')
    a = archive.lower()
    if any(w in a for w in ('instagram', 'ig_export')) or any(w in n for w in ('instagram', 'your_instagram_activity', 'instagram_activity')):
        platform = 'Instagram'
    elif any(w in a for w in ('spotify', 'streaming_history')) or any(w in n for w in ('spotify', 'streaming_history', 'endsong_')):
        platform = 'Spotify'
    else:
        platform = 'Unknown'
    if platform == 'Spotify':
        if any(x in n for x in ('streaming_history', 'endsong', 'streaminghistory')):
            group = 'Listening history'
        elif 'playlist' in n:
            group = 'Playlists'
        elif 'search' in n:
            group = 'Searches'
        elif 'library' in n or 'saved' in n:
            group = 'Saved library'
        elif 'follow' in n:
            group = 'Following'
        else:
            group = 'Other structured account data'
    elif platform == 'Instagram':
        if 'message' in n or 'inbox' in n or 'chat' in n:
            group = 'Messages (metadata only)'
        elif 'like' in n:
            group = 'Likes'
        elif 'saved' in n or 'bookmark' in n:
            group = 'Saved content'
        elif 'following' in n or 'follower' in n:
            group = 'Followers / following'
        elif 'search' in n:
            group = 'Search history'
        elif 'comment' in n:
            group = 'Comments'
        elif 'story' in n or 'stories' in n:
            group = 'Stories metadata'
        elif 'reel' in n:
            group = 'Reels metadata'
        elif 'ad_' in n or '/ads' in n:
            group = 'Advertising / interests'
        elif 'media' in n or 'post' in n:
            group = 'Posts / media metadata'
        else:
            group = 'Other structured account data'
    else:
        group = 'Unclassified'
    return platform, group


def update(report, platform, group, records, size):
    b = report[(platform, group)]
    b['files'] += 1
    b['size_bytes'] += size
    b['records'] += len(records)
    b['keys'].update(k for rec in records[:200] if isinstance(rec, dict) for k in rec if k in FEATURE_KEYS)
    for rec in records:
        if not isinstance(rec, dict):
            continue
        d = record_date(rec)
        if d:
            b['dated'] += 1
            b['first'] = d if b['first'] is None or d < b['first'] else b['first']
            b['last'] = d if b['last'] is None or d > b['last'] else b['last']
        if platform == 'Spotify' and group == 'Listening history':
            if 'ms_played' in rec or 'msPlayed' in rec:
                b['duration_available'] += 1
            if 'skipped' in rec:
                b['skip_available'] += 1
            if rec.get('spotify_track_uri'):
                b['unique_tracks'].add(rec['spotify_track_uri'])
            if rec.get('master_metadata_album_artist_name'):
                b['unique_artists'].add(rec['master_metadata_album_artist_name'])


def empty_bucket():
    return {'files': 0, 'records': 0, 'dated': 0, 'first': None, 'last': None,
            'size_bytes': 0, 'keys': set(), 'duration_available': 0,
            'skip_available': 0, 'unique_tracks': set(), 'unique_artists': set()}


def audit_bytes(blob, name, label, report, errors):
    platform, group = classify(name, label)
    if platform == 'Unknown':
        errors['unknown_platform_files'] += 1
        return
    try:
        if name.lower().endswith('.json'):
            obj = json.loads(blob.decode('utf-8-sig'))
            records = find_record_list(obj)
            update(report, platform, group, records, len(blob))
        else:
            text = blob.decode('utf-8-sig', errors='replace')
            rows = list(csv.DictReader(io.StringIO(text)))
            update(report, platform, group, rows, len(blob))
    except (UnicodeError, json.JSONDecodeError, csv.Error, ValueError, MemoryError):
        errors['failed_parsing'] += 1


def process_zip(path, report, errors):
    try:
        with zipfile.ZipFile(path) as zf:
            errors['zip_archives'] += 1
            for info in zf.infolist():
                ext = Path(info.filename).suffix.lower()
                if info.is_dir():
                    continue
                if ext not in ALLOWED_FORMATS:
                    errors['ignored_non_structured'] += 1
                    continue
                if info.file_size > MAX_UNCOMPRESSED_FILE:
                    errors['too_large_to_parse'] += 1
                    continue
                errors['structured_files'] += 1
                try:
                    audit_bytes(zf.read(info), info.filename, path.name, report, errors)
                except (OSError, RuntimeError, zipfile.BadZipFile, MemoryError):
                    errors['failed_parsing'] += 1
    except (OSError, zipfile.BadZipFile):
        errors['failed_archives'] += 1


def main():
    ap = argparse.ArgumentParser(description='Local aggregate audit of Spotify and Instagram personal exports')
    ap.add_argument('folder', help='Folder containing Spotify and Instagram ZIP archives (or extracted folders)')
    ap.add_argument('--output', help='Optional location for an aggregate-only JSON summary')
    args = ap.parse_args()
    folder = Path(args.folder).expanduser()
    if not folder.is_dir():
        ap.error('The folder does not exist. Please provide an existing folder containing your export files.')
    report = defaultdict(empty_bucket)
    errors = Counter()
    zip_files = sorted(folder.rglob('*.zip'))
    if zip_files:
        for z in zip_files:
            process_zip(z, report, errors)
    else:
        for p in folder.rglob('*'):
            if not p.is_file() or p.suffix.lower() not in ALLOWED_FORMATS:
                continue
            if p.stat().st_size > MAX_UNCOMPRESSED_FILE:
                errors['too_large_to_parse'] += 1
                continue
            errors['structured_files'] += 1
            try:
                audit_bytes(p.read_bytes(), str(p.relative_to(folder)), folder.name, report, errors)
            except (OSError, MemoryError):
                errors['failed_parsing'] += 1
    print('DSA210 — SPOTIFY & INSTAGRAM LOCAL DATA AUDIT')
    print('Only aggregate counts, dates, and generic field names are reported.')
    print('No titles, messages, artist names, file paths, URLs or user identifiers are printed.\n')
    if not report:
        print('No recognized Spotify or Instagram JSON/CSV datasets found.')
        print('Check that ZIP names include Spotify or Instagram, and that exports contain JSON/CSV files.')
    out = {'audit':'spotify_instagram_inventory','sources':[], 'processing':dict(errors)}
    for (platform, group), b in sorted(report.items()):
        print(f'{platform} — {group}:')
        print(f'  Structured files: {b["files"]}; candidate records: {b["records"]:,}')
        print(f'  Dated records: {b["dated"]:,}; period: {b["first"] or "unknown"} to {b["last"] or "unknown"}')
        if b['keys']:
            print('  Recognized fields: ' + ', '.join(sorted(b['keys'])))
        if platform == 'Spotify' and group == 'Listening history':
            print(f'  Duration field records: {b["duration_available"]:,}; skip field records: {b["skip_available"]:,}')
            print(f'  Unique track IDs: {len(b["unique_tracks"]):,}; unique artist labels: {len(b["unique_artists"]):,}')
        out['sources'].append({'platform':platform,'category':group,'files':b['files'],
            'candidate_records':b['records'],'dated_records':b['dated'],
            'earliest':b['first'],'latest':b['last'],'recognized_fields':sorted(b['keys']),
            'duration_field_records':b['duration_available'],'skip_field_records':b['skip_available'],
            'unique_track_ids':len(b['unique_tracks']),'unique_artist_labels':len(b['unique_artists'])})
    print('\nOther processing details:')
    for k, v in sorted(errors.items()):
        print(f'  {k}: {v}')
    print('\nCaveat: counts reflect detectable JSON/CSV records. HTML-only exports and media are not parsed;')
    print('nested record lists or duplicate archive copies can lead to inaccurate totals.')
    if args.output:
        p = Path(args.output).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
        print('Aggregate-only summary written to specified output location.')

if __name__ == '__main__':
    main()

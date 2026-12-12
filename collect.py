#!/usr/bin/env python3
"""Collect original race reports and an auditable inventory. No pace calculations."""
import argparse
import csv
import hashlib
import io
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 30 * 1024 * 1024
FIELDS = ['source_id', 'series', 'season', 'circuit', 'session', 'document_type',
          'source_kind', 'url_basis', 'source_url', 'event_token']
LOG_FIELDS = FIELDS + ['attempted_at_utc', 'retrieved_at_utc', 'resolved_url',
    'http_status', 'status', 'filename', 'sha256', 'bytes', 'pages', 'identity_check', 'error']


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def load_manifest(path):
    with path.open(newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError('Manifest is missing required columns')
        rows = list(reader)
    ids = set()
    for row in rows:
        sid = row['source_id']
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', sid) or sid in ids:
            raise ValueError(f'Unsafe or duplicate source_id: {sid}')
        if not row['source_url'].startswith('https://'):
            raise ValueError(f'HTTPS URL required: {sid}')
        ids.add(sid)
    return rows


def fetch_pdf(url, timeout=20):
    # Retry transient server errors once; never retry denied or absent resources.
    for attempt in range(2):
        try:
            request = Request(url, headers={'User-Agent': 'ToprakStudy/0.1 (academic report collector)'})
            with urlopen(request, timeout=timeout) as response:
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError('Report exceeds 30 MB limit')
                if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:
                    raise ValueError('Response is not a complete PDF (possibly an HTML error page)')
                return data, response.geturl(), response.status
        except HTTPError as error:
            if error.code not in (500, 502, 503, 504) or attempt:
                raise
            time.sleep(2)


def inspect_pdf(data, row):
    # Identity checks help catch the wrong series/session; this is not lap parsing.
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    text = reader.pages[0].extract_text() or ''
    normalized = re.sub(r'\s+', '', text).casefold()
    tokens = [row['season'], row['event_token']]
    if row['series'] == 'worldsbk':
        race_number = re.match(r'race([12])', row['session'])
        tokens += ['WorldSBK', 'Race ' + race_number.group(1)]
    else:
        tokens += ['MotoGP']
    missing = [token for token in tokens if re.sub(r'\s+', '', token).casefold() not in normalized]
    if row['series'] == 'worldsbk' and ('redflag' in normalized or 'restart' in row['session']):
        missing.append('interrupted race; verify restart context')
    if row['series'] == 'motogp':
        heading = re.search(
            r'(?:GRAND\s+PRIX|RACE)(?:\s+PART\s+(\d+))?\s*\n\s*(?:CLASSIFICA\s*TION|CHRONOLOGICAL\s+ANAL\s*YSIS)', text, re.I
        )
        if not heading:
            missing.append('Sunday race session heading')
        elif heading.group(1):
            missing.append(f'multipart race (Part {heading.group(1)}); verify restart context')
    return len(reader.pages), ('pass' if not missing else 'review: ' + ', '.join(missing)), text


def last_success(root, sid, url):
    log = root / 'sources.csv'
    if not log.exists():
        return None
    with log.open(newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    for row in reversed(rows):
        if row['source_id'] == sid and row['source_url'] == url and row['sha256']:
            return row
    return None


def collect_one(row, root, refresh=False, timeout=20):
    result = {key: row[key] for key in FIELDS}
    result.update({key: '' for key in LOG_FIELDS if key not in result})
    result['attempted_at_utc'] = utc_now()
    previous = last_success(root, row['source_id'], row['source_url'])
    if previous:
        saved = root / previous['filename']
        if not saved.exists() or hashlib.sha256(saved.read_bytes()).hexdigest() != previous['sha256']:
            result.update(status='integrity_error', error='Saved report missing or changed; restore it before rerunning')
            return result
        if not refresh:
            for key in ['retrieved_at_utc', 'resolved_url', 'filename', 'sha256', 'bytes', 'pages', 'identity_check']:
                result[key] = previous[key]
            # Re-evaluate identity rules locally when they improve; no redownload.
            pages, identity, _ = inspect_pdf(saved.read_bytes(), row)
            result.update(pages=pages, identity_check=identity)
            result['status'] = 'cached'
            return result
    try:
        data, resolved, status = fetch_pdf(row['source_url'], timeout)
        result.update(http_status=status, resolved_url=resolved)
        pages, identity, preview = inspect_pdf(data, row)
        digest = hashlib.sha256(data).hexdigest()
        relative = Path('raw') / f"{row['series']}-{row['season']}" / f"{row['source_id']}_{digest}.pdf"
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != data:
                raise ValueError('Existing archive file has changed; refusing to overwrite')
        else:
            temporary = target.with_suffix('.part')
            try:
                with temporary.open('xb') as handle:
                    handle.write(data)
                temporary.rename(target)
                target.chmod(0o444)
            finally:
                temporary.unlink(missing_ok=True)
        working = root / 'working'
        working.mkdir(exist_ok=True)
        (working / f"{row['source_id']}_{digest[:12]}_first-page.txt").write_text(preview, encoding='utf-8')
        result.update(status='downloaded', retrieved_at_utc=utc_now(), filename=str(relative),
                      sha256=digest, bytes=len(data), pages=pages, identity_check=identity)
    except HTTPError as error:
        result.update(http_status=error.code, status='http_error', error=str(error))
    except (URLError, OSError, ValueError) as error:
        result.update(status='failed', error=f'{type(error).__name__}: {error}')
    except Exception as error:
        # Malformed PDFs fail explicitly and do not get recorded as collected data.
        result.update(status='failed', error=f'PDF processing: {type(error).__name__}: {error}')
    return result


def append_log(root, result):
    path = root / 'sources.csv'
    new = not path.exists()
    with path.open('a', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=LOG_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(result)


def write_status(root, manifest):
    latest = {}
    path = root / 'sources.csv'
    if path.exists():
        with path.open(newline='', encoding='utf-8') as handle:
            for row in csv.DictReader(handle):
                latest[(row['source_id'], row['source_url'])] = row
    counts = {}
    lines = ['# Collection status', '', f'Updated: {utc_now()}', '',
             'Download status is not analysis eligibility. Check race conditions, riders, interruptions and penalties later.', '',
             '| Source | Session | Status | Identity check | Host type |', '|---|---|---|---|---|']
    for row in manifest:
        result = latest.get((row['source_id'], row['source_url']), {})
        status = result.get('status', 'not_attempted')
        counts[status] = counts.get(status, 0) + 1
        lines.append(f"| {row['source_id']} | {row['session']} | {status} | {result.get('identity_check', '')} | {row['source_kind']} |")
    lines[4:4] = [json.dumps(counts, sort_keys=True), '']
    (root / 'collection-status.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--series', choices=['worldsbk', 'motogp'])
    parser.add_argument('--source', help='One source_id from config/reports.csv')
    parser.add_argument('--limit', type=int, help='Attempt only the first N selected sources')
    parser.add_argument('--refresh', action='store_true', help='Fetch again; archive revised PDFs separately')
    parser.add_argument('--include-mirrors', action='store_true', help='Also fetch explicitly labelled third-party copies')
    parser.add_argument('--list', action='store_true', help='Show the queue without downloading')
    parser.add_argument('--delay', type=float, default=1.0, help='Seconds between requests (minimum 0.5)')
    parser.add_argument('--timeout', type=float, default=20.0)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error('--limit must be positive')
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    manifest = load_manifest(ROOT / 'config' / 'reports.csv')
    selected = [row for row in manifest if (not args.series or row['series'] == args.series)
                and (not args.source or row['source_id'] == args.source)
                and (args.include_mirrors or row['source_kind'] == 'official')]
    if args.limit:
        selected = selected[:args.limit]
    if not selected:
        parser.error('No matching sources (mirrors require --include-mirrors)')
    if args.list:
        for row in selected:
            print(row['source_id'], row['source_url'])
        return 0
    try:
        import pypdf  # noqa: F401
    except ImportError:
        parser.error('Install the PDF reader first: python3 -m pip install -r requirements.txt')
    failed = 0
    try:
        for index, row in enumerate(selected):
            result = collect_one(row, ROOT, refresh=args.refresh, timeout=args.timeout)
            append_log(ROOT, result)
            print(f"[{index + 1}/{len(selected)}] {row['source_id']}: {result['status']} {result['identity_check']} {result['error']}", flush=True)
            failed += result['status'] not in ('downloaded', 'cached') or result['identity_check'] != 'pass'
            if index < len(selected) - 1 and result['status'] != 'cached':
                time.sleep(max(0.5, args.delay))
    finally:
        write_status(ROOT, manifest)
    print(f'Finished. {failed} sources need attention. See collection-status.md.')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())

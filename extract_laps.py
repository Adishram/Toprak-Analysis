"""Extract public timing into auditable tables, retaining flags and rejected rows.

This is data preparation, not a tyre-wear or braking-style model.
"""
import csv
import hashlib
import re
from pathlib import Path
from collections import Counter, defaultdict
import pdfplumber
from pypdf import PdfReader
from collect import ROOT, load_manifest

TIME = r"(?:\d+[':])?\d{1,3}\.\d{3}"
NUMBER = re.compile(TIME)
WSBK_HEADER = re.compile(r"^(\d+°|RET|DSQ|DNS|NC)\s+(\d+)\s+(.+?)(?:\s+\(|$)")
GP_NAME = re.compile(r'^(.*?)\s+(APRILIA|DUCATI|YAMAHA|HONDA|KTM)\s+([A-Z]{3})$')
BASE = ['source_id','series','season','circuit','session','source_file','sha256']
LAP_FIELDS = BASE + ['page','column','rider_number','rider_name','manufacturer','lap',
    'lap_time_s','sector1_s','sector2_s','sector3_s','sector4_s','speed_kmh','local_time',
    'run','front_tyre','rear_tyre','front_tyre_status','rear_tyre_status',
    'pit_flag','cancellation_flag','first_lap','incident_review','timing_completeness','sector_sum_error_s','raw_line']
ISSUE_FIELDS = ['source_id','rider_number','page','column','issue','raw_line']


def seconds(value):
    parts = re.split("[':]", value)
    return round(float(parts[-1]) + (60 * int(parts[0]) if len(parts) == 2 else 0), 3)


def write_csv(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def parse_lap(line, series):
    """Only parse unambiguous complete rows; ambiguous rows stay in issues.csv."""
    start = re.match(r'^(\d+)\s+', line)
    if not start:
        return None
    lap = int(start.group(1))
    rest = line[start.end():]
    local = re.search(r"\d{1,2}:\d{2}'\d{2}\.\d{3}$", rest)
    local_time = local.group(0) if local else ''
    if local:
        rest = rest[:local.start()]
    speed_match = re.search(r'(?<![\d.])\d{1,3}[.,]\d(?!\d)', rest)
    speed = float(speed_match.group().replace(',', '.')) if speed_match else ''
    if speed_match:
        rest = rest[:speed_match.start()] + rest[speed_match.end():]
    times = NUMBER.findall(rest)
    # Validate unused characters so a changed format cannot silently shift columns.
    residual = NUMBER.sub('', rest)
    residual = re.sub(r'[PC*\s]', '', residual)
    if residual:
        raise ValueError('unrecognized timing characters')
    if series == 'worldsbk':
        if len(times) == 5:
            sectors, lap_time = times[:4], times[4]
        elif len(times) == 4 and lap == 1:
            sectors, lap_time = ['', *times[:3]], times[3]
        elif 1 <= len(times) < 5 and "'" in times[-1]:
            # The terminal minute:second value is the printed lap time. Keep it,
            # but do not guess which sector columns the remaining values occupied.
            sectors, lap_time = [''] * 4, times[-1]
        else:
            raise ValueError('incomplete or ambiguous WorldSBK timing row')
    else:
        if len(times) == 5:
            lap_time, sectors = times[0], times[1:]
        elif 1 <= len(times) < 5 and "'" in times[0]:
            lap_time, sectors = times[0], [''] * 4
        else:
            raise ValueError('incomplete or ambiguous MotoGP timing row')
    parsed = dict(lap=lap, lap_time_s=seconds(lap_time), speed_kmh=speed,
                  local_time=local_time, pit_flag=bool(re.search(r'P', rest)),
                  cancellation_flag=('*' in rest or 'C' in rest), first_lap=(lap == 1),
                  incident_review='unreviewed',
                  timing_completeness='complete' if all(sectors) else 'missing_sectors', raw_line=line)
    for i, value in enumerate(sectors, 1):
        parsed[f'sector{i}_s'] = seconds(value) if value else ''
    parsed['sector_sum_error_s'] = round(sum(seconds(t) for t in sectors) - seconds(lap_time), 3) if all(sectors) else ''
    return parsed


def extract_report(meta, path):
    reader = PdfReader(path)
    page_texts = [page.extract_text() or '' for page in reader.pages]
    if meta['series'] == 'worldsbk':
        pages = [i for i,t in enumerate(page_texts) if 'Chronological Analysis Race' in t]
    else:
        pages = list(range(len(page_texts)))
    if not pages:
        raise ValueError('No chronological race-analysis pages found')
    records, issues, riders = [], [], {}
    current = None
    pending_name = None
    state = {}
    with pdfplumber.open(path) as pdf:
        for index in pages:
            page = pdf.pages[index]
            # Tables read down the left column, then down the right column.
            for column, bounds in [('left',(0,0,page.width/2,page.height)),
                                   ('right',(page.width/2,0,page.width,page.height))]:
                text = page.crop(bounds).extract_text(x_tolerance=2, y_tolerance=3) or ''
                for line in text.splitlines():
                    issue_base = dict(source_id=meta['source_id'], page=index+1,
                                      column=column, rider_number=current or '', raw_line=line)
                    if meta['series'] == 'worldsbk':
                        header = WSBK_HEADER.match(line)
                        if header:
                            current = header.group(2)
                            riders.setdefault(current, dict(rider_number=current,rider_name=header.group(3),
                                manufacturer='',reported_status=header.group(1),expected_laps='',race_time_s=''))
                            state = dict(run='',front_tyre='',rear_tyre='',front_tyre_status='',rear_tyre_status='')
                            continue
                        total = re.match(rf'^Race Time\s+({TIME})$', line)
                        if total and current:
                            riders[current]['race_time_s'] = seconds(total.group(1))
                    else:
                        name = GP_NAME.match(line)
                        if name:
                            pending_name = name.groups()
                            current = None
                            state = dict(run='',front_tyre='',rear_tyre='',front_tyre_status='',rear_tyre_status='')
                            continue
                        rank = re.match(r'^(\d+(?:st|nd|rd|th)|NC|RET)\s+(\d+)\s*$', line)
                        if rank and pending_name:
                            current = rank.group(2)
                            riders.setdefault(current, dict(rider_number=current,rider_name=pending_name[0],
                                manufacturer=pending_name[1],reported_status=rank.group(1),expected_laps='',race_time_s=''))
                            pending_name = None
                            continue
                        total = re.search(r'Runs=\d+ Total laps=(\d+)', line)
                        if total and current:
                            riders[current]['expected_laps'] = int(total.group(1))
                        tyre = re.match(r'Run #\s*(\d+)\s+Front Tyre\s+(\S+)\s+Rear Tyre\s+(\S+)', line)
                        if tyre and current:
                            state.update(run=int(tyre.group(1)),front_tyre=tyre.group(2),rear_tyre=tyre.group(3),
                                         front_tyre_status='',rear_tyre_status='')
                        tyre_status = re.match(r'(New|Used) Tyre\s+(New|Used) Tyre', line)
                        if tyre_status and current:
                            state.update(front_tyre_status=tyre_status.group(1),rear_tyre_status=tyre_status.group(2))
                    if not re.match(r'^\d+\s+', line) or not NUMBER.search(line):
                        continue
                    # Table footers/circuit lengths are not lap rows.
                    if not current:
                        issues.append(dict(issue_base, issue='numeric row without a rider block'))
                        continue
                    try:
                        parsed = parse_lap(line, meta['series'])
                        if parsed:
                            records.append(dict(meta, page=index+1,column=column,**riders[current],**state,**parsed))
                    except ValueError as error:
                        issues.append(dict(issue_base, rider_number=current, issue=str(error)))
    for number, rider in riders.items():
        laps = [r for r in records if r['rider_number'] == number]
        count = len(laps)
        if rider['expected_laps'] != '' and count != rider['expected_laps']:
            issues.append(dict(source_id=meta['source_id'],rider_number=number,
                issue=f"row count {count} != reported total laps {rider['expected_laps']}"))
        counts = Counter(r['lap'] for r in laps)
        if any(n > 1 for n in counts.values()):
            issues.append(dict(source_id=meta['source_id'],rider_number=number,issue='duplicate lap numbers'))
        if laps and sorted(counts) != list(range(1,max(counts)+1)):
            issues.append(dict(source_id=meta['source_id'],rider_number=number,issue='missing lap numbers'))
        if rider['race_time_s'] != '' and count:
            difference = round(sum(r['lap_time_s'] for r in laps) - rider['race_time_s'],3)
            if abs(difference) > .01:
                issues.append(dict(source_id=meta['source_id'],rider_number=number,
                    issue=f'lap-time sum differs from printed race time by {difference}s'))
        for lap in laps:
            error = lap['sector_sum_error_s']
            if error != '' and abs(error) > .005:
                issues.append(dict(source_id=meta['source_id'],rider_number=number,page=lap['page'],column=lap['column'],
                    issue=f"lap {lap['lap']}: sector sum differs from lap time by {error}s",raw_line=lap['raw_line']))
        rider['extracted_laps'] = count
    return records, issues, [dict(meta,**r) for r in riders.values()], page_texts


def main():
    manifest = load_manifest(ROOT / 'config/reports.csv')
    with (ROOT / 'sources.csv').open() as handle:
        saved = {(r['source_id'],r['source_url']):r for r in csv.DictReader(handle) if r['filename']}
    out = ROOT / 'working'
    out.mkdir(exist_ok=True)
    context_dir = out / 'race-context'
    context_dir.mkdir(exist_ok=True)
    all_laps, all_issues, all_riders = [], [], []
    for entry in manifest:
        if entry['source_kind'] != 'official' or entry['document_type'] not in ('complete_packet','analysis'):
            continue
        source = saved.get((entry['source_id'],entry['source_url']))
        if not source:
            all_issues.append(dict(source_id=entry['source_id'],issue='source not downloaded'))
            continue
        path = ROOT / source['filename']
        if hashlib.sha256(path.read_bytes()).hexdigest() != source['sha256']:
            raise ValueError(f'Archive changed: {path}')
        meta = {key:entry[key] for key in BASE if key in entry}
        meta.update(source_file=source['filename'],sha256=source['sha256'])
        laps, issues, riders, pages = extract_report(meta,path)
        all_laps.extend(laps); all_issues.extend(issues); all_riders.extend(riders)
        # Preserve full text for race-control/conditions review without guessing lap flags.
        context = '\n'.join(f'\n--- PDF PAGE {i+1} ---\n{t}' for i,t in enumerate(pages))
        (context_dir / f"{entry['source_id']}.txt").write_text(context,encoding='utf-8')
        print(f"{entry['source_id']}: {len(laps)} lap rows, {len(issues)} checks to review",flush=True)
    write_csv(out/'laps.csv',all_laps,LAP_FIELDS)
    focus = [r for r in all_laps if any(name in r['rider_name'].upper() for name in ['RAZGATLIOGLU','VAN DER MARK','MILLER','QUARTARARO','RINS'])]
    write_csv(out/'focus-laps.csv',focus,LAP_FIELDS)
    write_csv(out/'extraction-issues.csv',all_issues,ISSUE_FIELDS)
    write_csv(out/'rider-coverage.csv',all_riders,BASE+['rider_number','rider_name','manufacturer','reported_status','expected_laps','extracted_laps','race_time_s'])
    print(f'Saved {len(all_laps)} rows; {len(focus)} focus-rider rows. {len(all_issues)} checks need review. No performance statistics calculated.')


if __name__ == '__main__':
    main()

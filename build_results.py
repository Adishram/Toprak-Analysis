"""Extract official classification rows; require explicit context decisions for pace.

Run: .venv/bin/python build_results.py
Inputs: archived official PDFs, working/race-review.csv, analysis/race-context-decisions.csv.
Outputs are regenerated; handwritten decisions are preserved.
"""
from pathlib import Path
import re
from datetime import datetime
import pandas as pd
import pdfplumber
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'analysis'


def seconds(value):
    value = value.strip().replace(',', '.')
    if not value:
        return None
    if re.fullmatch(r"\d+'\d{2}\.\d{3}", value):
        m, s = value.split("'")
        return int(m) * 60 + float(s)
    if re.fullmatch(r'\d+\.\d{3}', value):
        return float(value)
    return None


def run():
    review = pd.read_csv(ROOT / 'working/race-review.csv')
    # Initial red-flag segments do not constitute additional sporting races.
    review = review.loc[~review.session.isin(['race2_red_flag', 'race_part1'])]
    races, results, contexts, issues = [], [], [], []
    for item in review.itertuples(index=False):
        path = ROOT / item.classification_source_file
        reader = PdfReader(path)
        text = '\n'.join(p.extract_text() or '' for p in reader.pages[:2])
        context_dir = OUT / 'classification-context'
        context_dir.mkdir(parents=True, exist_ok=True)
        (context_dir / f'{item.source_id}.txt').write_text(text)
        with pdfplumber.open(path) as pdf:
            page = pdf.pages[0]
            words = page.extract_words()
            header = next(w for w in words if w['text'] == 'Pos')
            y0 = header['top']
            # A result row must have a rider number in the number column.
            number_bounds = (62, 77) if item.series == 'worldsbk' else (67, 83)
            anchors = [w for w in words if w['top'] > y0 + 4 and w['top'] < 700
                       and number_bounds[0] <= w['x0'] <= number_bounds[1]
                       and re.match(r'^\d+(?:[A-Z].*)?$', w['text'])]
            records = []
            for anchor in anchors:
                y = anchor['top']
                line = [w for w in words if abs(w['top'] - y) < 3]

                def col(left, right):
                    return ' '.join(w['text'] for w in sorted(line, key=lambda w: w['x0'])
                                    if left <= (w['x0'] + w['x1']) / 2 < right)

                num = int(re.match(r'^\d+', anchor['text'])[0])
                if item.series == 'worldsbk':
                    pos, grid, ll, gap = col(25, 46), col(46, 61), col(360, 377), col(377, 415)
                    if not (pos.isdigit() or pos in ['RET', 'NS', 'DSQ', 'NC', 'DNS']):
                        continue
                    rider = col(61, 143)
                    rider = re.sub(r'^\d+', '', rider).strip()
                    team = col(160, 267)
                    status = 'finished' if pos.isdigit() else {'RET': 'dnf', 'NS': 'dns', 'DNS': 'dns', 'DSQ': 'dsq', 'NC': 'dnf'}[pos]
                    if not ll.isdigit():
                        issues.append(dict(source_id=item.source_id, rider_number=num, issue='Blank official completed-lap count'))
                    record = dict(rider_number=num, rider_name=rider, grid_position=int(grid) if grid.isdigit() else None,
                                  finish_position=int(pos) if pos.isdigit() else None, finish_status=status,
                                  started='no' if status == 'dns' else 'yes', laps_completed=int(ll) if ll.isdigit() else 0 if status == 'dns' else None,
                                  gap_to_winner_s=0.0 if pos == '1' else seconds(gap), total_time_s=None, team=team)
                else:
                    pos, rider, team, total, gap = col(30, 50), col(83, 204), col(223, 385), col(430, 488), col(522, 568)
                    # The last section header above this row determines outcome.
                    above = [w for w in words if y0 < w['top'] < y]
                    section_lines = {}
                    for w in above:
                        section_lines.setdefault(round(w['top']), []).append(w)
                    section = 'finished'
                    for _, row in sorted(section_lines.items()):
                        s = ' '.join(w['text'] for w in sorted(row, key=lambda w: w['x0'])).lower()
                        if 'not classified' in s: section = 'dnf'
                        if 'not finished first lap' in s: section = 'first_lap_dnf'
                        if 'not on restart grid' in s: section = 'not_restart'
                        if 'not started' in s or 'did not start' in s: section = 'dns'
                        if 'disqualified' in s: section = 'dsq'
                    if not rider or not re.search(r'[A-Za-z]', rider): continue
                    if section == 'not_restart':
                        # Full-race DNS cannot be inferred from absence at a restart.
                        issues.append(dict(source_id=item.source_id, rider_number=num, issue='Not on restart grid: needs full sporting-race outcome review'))
                        continue
                    status = 'dnf' if section == 'first_lap_dnf' else section
                    laps_match = re.search(r'(\d+)\s+lap', gap, re.I)
                    distance = int(re.search(r'AFTER\s+(\d+)\s+LAPS', text.replace('CLASSIFICA TION', 'CLASSIFICATION'))[1])
                    completed = distance - int(laps_match[1]) if laps_match else (0 if section in ['first_lap_dnf', 'dns'] else distance if status == 'finished' else None)
                    if completed is None:
                        issues.append(dict(source_id=item.source_id, rider_number=num, issue='Official non-finisher distance unresolved'))
                    record = dict(rider_number=num, rider_name=rider, grid_position=None,
                                  finish_position=int(pos) if pos.isdigit() and status == 'finished' else None,
                                  finish_status=status, started='no' if status == 'dns' else 'yes',
                                  laps_completed=completed, total_time_s=seconds(total),
                                  gap_to_winner_s=0.0 if pos == '1' else seconds(gap), team=team)
                record.update(source_file=item.classification_source_file, source_page=1,
                              front_tyre=None, rear_tyre=None)
                records.append(record)
        assert records and len({r['rider_number'] for r in records}) == len(records), item.source_id
        winner = [r for r in records if r['finish_position'] == 1]
        assert len(winner) == 1, item.source_id
        winner = winner[0]
        if item.series == 'worldsbk':
            date = re.search(r'(\d{2}/\d{2}/2025)\b', text)[1]
            date = datetime.strptime(date, '%d/%m/%Y').date().isoformat()
            race_time = re.search(r"Time of Race\s+(\d+'\d{2}\.\d{3})", text)
            if race_time: winner['total_time_s'] = seconds(race_time[1])
        else:
            dm = re.search(r'\b(?:Sunday|Saturday|Monday),\s+([A-Za-z]+\s+\d{1,2},\s+2026)', text)
            assert dm, item.source_id
            date = datetime.strptime(dm[1], '%B %d, %Y').date().isoformat()
        token = item.source_id.split('_')[1]
        session = 'race2' if item.series == 'worldsbk' and 'race2' in item.session else 'race1' if item.series == 'worldsbk' else 'race'
        weekend = f'{item.series}_{item.season}_{token}'
        race_id = f'{weekend}_{session}'
        pair_numbers = [1, 60] if item.series == 'worldsbk' else [7, 43]
        selected = [r for r in records if r['rider_number'] in pair_numbers or r['finish_position'] == 1 or (item.series == 'motogp' and r['rider_number'] in [20, 42])]
        for record in selected:
            record['race_id'] = race_id
            record['role'] = 'toprak' if record['rider_number'] == pair_numbers[0] else 'teammate' if record['rider_number'] == pair_numbers[1] else 'other'
            results.append(record)
        pair = [r for r in selected if r['rider_number'] in pair_numbers]
        assert len(pair) == 2, (item.source_id, pair)
        assert pair[0]['team'] == pair[1]['team'], (item.source_id, pair)
        dry = bool(re.search(r'(?:Condition:TRACK\s+Dry|Race condition:\s*Dry)', text))
        # MotoGP PDF extraction puts Dry before Race condition; accept that exact label on page 2.
        if item.series == 'motogp':
            page2 = reader.pages[-1].extract_text() or ''
            dry = bool(re.search(r'^Dry\s*$', page2, re.M))
        interrupted = bool(re.search(r'RED FLAG|RED-FLAG|RACE PART|GRAND PRIX PART|restart', text, re.I))
        races.append(dict(source_id=item.source_id, race_id=race_id, weekend_id=weekend, series=item.series,
            season=item.season, circuit=item.circuit, race_date=date, event_order=None,
            winner_laps=winner['laps_completed'], weather='dry' if dry else 'unknown', interrupted=str(interrupted).lower(),
            mandatory_pit_stop='false', review_complete='no', pace_eligible='pending', exclusion_reason='Context review pending'))
        contexts.append(dict(source_id=item.source_id, race_id=race_id, weather='dry' if dry else 'unknown',
            interrupted=interrupted, main_pair_full_finish=all(r['finish_status']=='finished' and r['laps_completed']==winner['laps_completed'] for r in pair),
            main_results='; '.join(f"{r['rider_name']}: {r['finish_status']} P{r['finish_position']} L{r['laps_completed']}" for r in pair)))
    races = pd.DataFrame(races)
    weekends = races.groupby(['series', 'weekend_id']).race_date.min().reset_index().sort_values(['series', 'race_date'])
    weekends['event_order'] = weekends.groupby('series').cumcount() + 1
    races = races.drop(columns='event_order').merge(weekends[['weekend_id', 'event_order']], on='weekend_id', validate='many_to_one')
    decisions_path = OUT / 'race-context-decisions.csv'
    if decisions_path.exists():
        decisions = pd.read_csv(decisions_path, dtype=str, keep_default_na=False).set_index('source_id')
        for idx, race in races.iterrows():
            if race.source_id not in decisions.index: continue
            decision = decisions.loc[race.source_id]
            for col in ['weather', 'interrupted', 'mandatory_pit_stop', 'review_complete', 'pace_eligible', 'exclusion_reason']:
                races.at[idx, col] = decision[col]
    results = pd.DataFrame(results)
    assert not results.duplicated(['race_id', 'rider_number']).any()
    for file, table in [('races.csv', races), ('results.csv', results), ('classification-review-candidates.csv', pd.DataFrame(contexts)), ('classification-extraction-issues.csv', pd.DataFrame(issues, columns=['source_id','rider_number','issue']))]:
        table.to_csv(OUT / file, index=False)
    print(f'Extracted {len(races)} sporting races and {len(results)} selected rider results.')
    print(pd.DataFrame(contexts).to_string(index=False))


if __name__ == '__main__':
    run()

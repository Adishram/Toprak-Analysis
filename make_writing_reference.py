"""Build a factual writing reference from saved study outputs, without writing the article."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent
A = ROOT / 'analysis'
DEST = ROOT / 'notes' / 'writing-reference'
DEST.mkdir(parents=True, exist_ok=True)


def load(name):
    return pd.read_csv(A / (name + '.csv'))


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |',
                      '| ' + ' | '.join(['---'] * len(headers)) + ' |'] +
                     ['| ' + ' | '.join(str(x).replace('|','/') for x in row) + ' |' for row in rows])


def link(relative):
    return f'[{relative}]({ROOT / relative})'


def run():
    races, results, pairs, pace = [load(n) for n in ['races','results','paired_laps','pace_by_race']]
    consistency, progress, sector = [load(n) for n in ['consistency_by_race','progress_by_race','sector_by_race']]
    season, summary = load('season-summary'), load('results_summary')
    main = results.loc[results.role.isin(['toprak','teammate'])].merge(races, on='race_id',validate='many_to_one')
    stats = {}
    result_rows = []
    for series in ['worldsbk','motogp']:
        g=main.loc[main.series.eq(series)]
        joint=g.loc[g.finish_status.eq('finished')].pivot(index='race_id',columns='role',values='finish_position').dropna()
        pc=pace.loc[pace.series.eq(series)]
        co=consistency.loc[consistency.series.eq(series)]
        pr=progress.loc[progress.series.eq(series)]
        st=season.loc[season.series.eq(series)].iloc[0]
        stats[series]={'joint_finishes':len(joint),'toprak_ahead':int((joint.toprak<joint.teammate).sum()),
            'pace_races':len(pc),'paired_laps':int(pairs.series.eq(series).sum()),
            'pace_faster':int(pc.median_delta_pct.lt(0).sum()),
            'lower_residual_mad':int((co.toprak_residual_mad_pct<co.teammate_residual_mad_pct).sum()),
            'median_toprak_residual_mad_pct':float(co.toprak_residual_mad_pct.median()),
            'median_teammate_residual_mad_pct':float(co.teammate_residual_mad_pct.median()),
            'progress_races':len(pr),'late_improved':int(pr.change_pp.lt(0).sum()),
            'late_worsened':int(pr.change_pp.gt(0).sum()),'median_change_pp':float(pr.change_pp.median()),
            'included_weekends':int(st.included_weekends),'weekend_mean_pct':float(st.equal_weekend_mean_gap_pct),
            'bootstrap_low_pct':float(st.bootstrap_low_pct),'bootstrap_high_pct':float(st.bootstrap_high_pct)}
        for role in ['toprak','teammate']:
            g1=g.loc[g.role.eq(role)]; finish=g1.loc[g1.finish_status.eq('finished')]
            sm=summary.loc[summary.series.eq(series)&summary.role.eq(role)].iloc[0]
            row=[series,role,int(sm.starts),int(sm.finishes),int(sm.dnfs),f'{sm.dnf_rate_pct:.2f}%',
                 f'{finish.finish_position.median():.1f}',int(finish.finish_position.eq(1).sum()),int(finish.finish_position.le(3).sum())]
            result_rows.append(row)
    (DEST/'reference-statistics.json').write_text(json.dumps(stats,indent=2)+'\n')
    inputs=['races','results','paired_laps','pace_by_race','consistency_by_race','progress_by_race','sector_by_race','season-summary']
    hashes={name+'.csv':hashlib.sha256((A/(name+'.csv')).read_bytes()).hexdigest() for name in inputs}
    (DEST/'input-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
    s=stats
    text=f'''# Writing reference: Toprak's transition from WorldSBK to MotoGP

**Purpose:** a checked reference to write from in your own voice. This is not a finished
article. It separates what we measured, how we measured it, and what remains a hypothesis.
Prepared from the saved outputs on 1 November 2026. If you change the analysis inputs,
regenerate this reference before copying numbers into the article.

## 1. The research question and the strongest answer available

**Question:** How did Toprak's results, race pace and consistency differ between his 2025
WorldSBK long races and the collected 2026 MotoGP Sunday races, relative to his teammates?

The data supports a change from a large advantage over van der Mark in the included
WorldSBK races to a mixed, much closer comparison with Miller in MotoGP. It also shows a
large deterioration in absolute finishing results. These are related observations with
different denominators, not a controlled experiment proving which component caused them.

The important distinction for your argument is **absolute competitiveness versus
teammate-relative competitiveness**. Being close to Miller does not establish that Toprak
was close to the leading MotoGP riders. It also cannot establish that the Yamaha alone was
responsible: a teammate is another rider, not a measurement of the machine's potential.

Use language such as “shows”, “supports”, “challenges”, or “is consistent with”. Reserve
“proves” for a narrowly defined mathematical statement, such as the four mean sector gaps
adding to the reconstructed mean lap gap. We did not identify a causal riding-style effect.

**Headline check:** the earlier “no points” idea needs correcting before publication.
The archived Hungarian GP classification places Toprak 11th and explicitly awards five
points; the Austin report also records a points-scoring finish. Cite the classification
if you discuss points. This project has not built a complete championship points table.
Do not describe the MotoGP collection as his completed full 2026 season.

## 2. Where the data came from

The measurements came from archived **official result PDFs**, rather than fan result lists.

- **WorldSBK 2025:** official report packets at `resources.worldsbk.com`. These contain
  race classifications, event highlights and chronological lap/sector analysis. Race 1
  and Race 2 are included; Superpole races are outside this study.
- **MotoGP 2026:** official classification and Analysis PDFs at the official MotoGP
  results service, as recorded in the source manifest. Sunday Grands Prix are included;
  Sprints and testing sessions are outside this study.
- The main reference riders are **Michael van der Mark** in WorldSBK and **Jack Miller**
  in MotoGP. The printed classification team verifies the teammate pairing. Selected
  results also include the official race winner and Quartararo/Rins where applicable.
- We archived the documents locally. The source manifest retains exact URLs, retrieval
  timestamps, local filenames, SHA-256 hashes and download/identity checks.

An optional Austin mirror exists in the archive, but it was not substituted for the
official reports in this analysis. The manifest includes repeated collection attempts;
its row count is not the number of unique races or documents.

**Traceability:** {link('sources.csv')}. The accompanying `source-ledger.csv` in this
reference folder maps every report actually used to its exact URL and saved file.
For a claim about a result use classification page 1; for weather/incidents use the
recorded event-log page; for a lap use the `page` in the lap table. PDF viewer page
numbers can differ from a report's printed internal page numbering.

These are the official classifications available in the archive; several reports carry
provisional-results wording. We have not independently checked every subsequent appeal
or revision. An official report is stronger evidence than an unsourced list, but its
publication status and date still matter.

## 3. What one row means and how the sample changes

| Table | One row represents | Why it exists |
|---|---|---|
| `working/laps.csv` | One rider's extracted lap in one timing source/segment | Original timing observations |
| `analysis/races.csv` | One sporting race | Dates, official distance and context decisions |
| `analysis/results.csv` | One selected rider's official result in one race | Finishes, retirements and source references |
| `analysis/paired_laps.csv` | Toprak and teammate on the same race-lap number | Direct within-race pace comparison |
| `analysis/pace_by_race.csv` | One eligible race's paired-gap summary | Avoid giving long races more independent observations |
| `analysis/pace-by-weekend.csv` | One included weekend's average race summary | Equal weekend weighting |

### Sample counts you can report

{table(['Stage','WorldSBK 2025','MotoGP 2026','Total'],[
 ['Sporting races in results',24,17,41],
 ['Races in primary pace comparison',s['worldsbk']['pace_races'],s['motogp']['pace_races'],len(pace)],
 ['Matched laps in pace comparison',s['worldsbk']['paired_laps'],s['motogp']['paired_laps'],len(pairs)],
 ['Included weekends for pace',s['worldsbk']['included_weekends'],s['motogp']['included_weekends'],sum(x['included_weekends'] for x in s.values())],
 ['Races meeting early/late window counts',s['worldsbk']['progress_races'],s['motogp']['progress_races'],len(progress)]])}

The WorldSBK results cover 2025 Race 1/2; the MotoGP collection runs from Buriram on
1 March through Mandalika on 11 October 2026. The first eligible pace races differ from
the first collected races. A season chart of eligible pace therefore does not depict
every start. The 144 result rows are selected rider entries, not the entire grids.

Some venues occur in only one championship. `cze` means **Most** for WorldSBK and **Brno**
for MotoGP, and must not be treated as a shared track. Silverstone contributes only to
MotoGP within-season context; no historical WorldSBK Silverstone results were included.

## 4. Extraction, validation and exclusions: your methods section

### Extraction and cross-checking

The collection validates PDF identities and records file hashes. Lap extraction uses
Python PDF parsers, including pypdf/pdfplumber, to preserve rider identity, lap number,
times, sectors, source file and page. Classification extraction reads the table columns
separately so grid, position, rider number, distance and gap are not confused.

Validation included row-key uniqueness (`source_id + rider_number + lap`), explicit
boolean parsing, missing-value inspection, positive/finite time checks and sector-sum
checks. Five independently read PDF spot checks agreed with the extraction, including
a missing sector and a pit-marked lap. Five checks are a spot audit, not proof that all
17,859 full-field extracted laps are error-free. Those 17,859 rows are not our statistical
sample; the primary pace sample is the 506 retained matched pairs.

Every selected rider's classification completed-lap count agrees with the corresponding
extracted lap count. Official total times were cross-checked against lap-time sums where
available. Printed 16-second post-race technical penalties explain differences for
Toprak/Miller/Rins at Catalunya and Quartararo at Silverstone. We kept official outcomes
and did not distribute a post-race penalty across lap times.

Missing values remain missing. In particular: absent WorldSBK tyre compounds are not
inferred; a blank sector is not zero; a “one lap” deficit is not a gap in seconds;
unprinted WorldSBK individual elapsed times were left blank. DNF finishing positions
are blank under our convention, even when a source displays an ordinal beside a rider.

### Sporting race versus restart segment

Portimao WorldSBK Race 2 and Catalunya MotoGP have separate initial/final timing sources.
The final available classification is counted once per sporting race. Balaton WorldSBK
Race 1 and Estoril Race 1 also have restart events in their logs. All four restarted
sporting races remain in results but are excluded from primary pace.

### Race selection

For pace, require dry conditions, no interruption/restart, no mandatory pit stop, both
main riders finishing the full winner distance, and a documented review of the available
classification/event log. Phillip Island's compulsory tyre-change format is separately
documented in the review notes. Retirement races remain in the outcomes analysis.

Balaton WorldSBK Race 2 is additionally excluded because van der Mark crashed and the
report does not establish a clear incident endpoint. He **finished 16th**: do not call
that a DNF. This conservative whole-race exclusion was an exploratory judgement made
after inspecting the record, and must not be described as a blind preregistered rule.

### Lap selection

Exclude lap 1, pit laps, invalid/nonpositive elapsed times, recorded affected incident
and penalty laps, and whole laps overlapping recorded local-yellow windows. Retain slow
laps that have no supported exclusion. Cancelled timing markers need interpretation:
they are not automatically evidence that elapsed race time is invalid.

Known exclusions include van der Mark's Cremona Race 2 position-drop interval, Toprak's
Jerez long-lap interval and Mugello last-lap infringement, Miller's Motegi crash/rejoin,
and recorded yellow windows at Estoril/Jerez. Penalty windows run from announcement to
completion, which conservatively covers the serving period rather than locating the
original offence exactly. Track-limit warnings alone do not remove laps.

WorldSBK clocks are mapped using printed completion times. MotoGP uses recorded race
start plus cumulative lap durations, with one-second padding for timestamp resolution.
The mapping and source evidence remain in {link('analysis/clock-to-lap-review.csv')}.

After matching riders, require **at least 10 pairs and 80% of the possible post-lap-1
pairs** in a race. Coverage = retained pairs / (official winner laps − 1). These are
practical teaching thresholds, not guarantees of unbiased sampling. Sensitivity to
different reasonable thresholds has not yet been systematically tested.

**Critical qualification:** race highlights are not a complete marshal flag feed.
Known recorded non-green windows were excluded; unrecorded yellows may remain. Say
“report-reviewed paired laps”, not “all laps were confirmed green and incident-free”.

Files: {link('analysis/race-context-decisions.csv')}, {link('analysis/lap_flags.csv')},
{link('analysis/pace_coverage.csv')}, and {link('analysis/REVIEW_NOTES.md')}.

## 5. Results: absolute outcomes and teammate head-to-head

### Method and reason

Count starts, finishes and DNFs separately. DNF rate = 100 × DNFs / starts. Compute
finishing-position medians only among finishers; do not give a DNF an invented finishing
place. The head-to-head includes only races where both riders finished. This is necessary
because a finishing-only chart can otherwise hide reliability and retirement outcomes.

{table(['Series','Rider role','Starts','Finishes','DNFs','DNF rate','Median finish (finishers)','Wins','Podiums'],result_rows)}

“Teammate” means van der Mark in WorldSBK, Miller in MotoGP. Wins/podiums here concern
only the long races in this collection; they are not complete championship totals that
include Superpole/Sprints.

- WorldSBK: Toprak finished ahead in **{s['worldsbk']['toprak_ahead']} of {s['worldsbk']['joint_finishes']} joint finishes**.
- MotoGP: Toprak finished ahead in **{s['motogp']['toprak_ahead']} of {s['motogp']['joint_finishes']} joint finishes**, with Miller ahead in the other six.

**Supports:** a large shift in recorded race outcomes, and much less teammate dominance
in MotoGP. **Does not establish:** that any particular DNF was caused by rider error or
machinery. A DNF flag alone does not distinguish crash, mechanical failure or other causes.
The equal MotoGP DNF rates describe three retirements apiece, not equal reliability mechanisms.

Use {link('figures/02-finishing-positions.png')} and {link('analysis/results_summary.csv')}.
The chart shows finishes only; explicitly add the non-finish counts in text/table.

**Caption ingredients:** official finishes in 24 WorldSBK and 17 MotoGP races; lower
position is better; DNF outcomes are reported separately; teammates differ by series.

## 6. Pace: how large was the teammate gap?

### Formula and why it is paired

For retained lap number l, let T_l be Toprak's elapsed time and M_l the teammate's:

`delta_s(l) = T_l − M_l`

`delta_pct(l) = 100 × (T_l / M_l − 1)`

Positive = Toprak slower; negative = Toprak faster. A hypothetical 101 s versus 100 s
gives +1%. This is a difference in lap duration, not a speed percentage or a finishing gap.
Summarise each race with the median of its paired gaps. The median is resistant to a few
large observations, but does not make incidents harmless; that is why raw traces and
sourced exclusions are retained. The median paired difference need not equal the
difference between separate rider medians. Matching lap number helps align race stage,
but does not match clock time, traffic, tyre history or physical track position.

### Saved numerical findings

- Toprak's race-median gap is negative in **{s['worldsbk']['pace_faster']}/{s['worldsbk']['pace_races']} WorldSBK races** and **{s['motogp']['pace_faster']}/{s['motogp']['pace_races']} MotoGP races**.
- Equal-weekend summary: **{s['worldsbk']['weekend_mean_pct']:+.3f}%** versus van der Mark, and **{s['motogp']['weekend_mean_pct']:+.3f}%** versus Miller.
- MotoGP examples: Brno **−0.307%** (20 pairs), Sachsenring **+0.580%** (29 pairs),
  Silverstone **+0.501%** (19 pairs), and Mugello **−0.004%** (21 pairs).
- WorldSBK examples: Misano Race 2 **−1.591%** (20 pairs) and Assen Race 2 **−0.468%** (20 pairs).

**Supports:** a clear advantage over van der Mark throughout the selected WorldSBK sample,
and a mixed, near-balanced average against Miller. “Toprak was uniformly slower than
Miller” is contradicted by seven included race-median comparisons.

**Does not establish:** that his underlying ability declined by a fixed percentage, that
MotoGP is easier/harder by this number, or that the Yamaha accounts for the whole gap to
the leaders. The references are different people on different machines at different
circuits in different seasons. A near-zero average can also hide sizeable opposing gaps.

Use {link('figures/03-teammate-pace-gaps.png')} and {link('analysis/pace_by_race.csv')}.
Raw traces: {link('figures/03-original-laps.png')}. A full race table appears in Appendix A.

## 7. Consistency: did the lap times become less repeatable?

### Method and reason

For a rider's retained times y, raw median absolute deviation is:

`MAD(y) = median(abs(y − median(y)))`

It measures typical spread in seconds, not pace. This is unscaled MAD, not standard
deviation. Gradual fuel/tyre/traffic-related changes can contribute to raw spread, so
also fit a separate least-squares straight line for each rider and race:

`fitted_time = intercept + slope × progress`, where `progress = lap / winner_laps`.

`residual = observed_time − fitted_time`

`residual_MAD_pct = 100 × MAD(residual) / median(observed_time)`

Both riders use the same retained paired laps. The fitted line removes a linear trend
descriptively; it is not a physical fuel or tyre model. Residual MAD can exceed raw MAD,
and a curved pattern can remain. Inspect the traces rather than assuming the adjustment
always improves or explains the data.

{table(['Measure','WorldSBK','MotoGP'],[
 ['Races with lower Toprak residual MAD',f"{s['worldsbk']['lower_residual_mad']}/13",f"{s['motogp']['lower_residual_mad']}/11"],
 ['Median across races: Toprak residual MAD (%)',f"{s['worldsbk']['median_toprak_residual_mad_pct']:.3f}",f"{s['motogp']['median_toprak_residual_mad_pct']:.3f}"],
 ['Median across races: teammate residual MAD (%)',f"{s['worldsbk']['median_teammate_residual_mad_pct']:.3f}",f"{s['motogp']['median_teammate_residual_mad_pct']:.3f}"]])}

The last two rows are medians of race-level spread measures, not pooled-lap MADs.
The count uses each race's own paired comparison; it cannot be recovered by comparing
the two medians alone.

**Supports:** a mixed consistency comparison in both championships. The saved summary
does not show a simple large increase in Toprak's typical residual spread in MotoGP.
**Does not establish:** equal consistency across series, no adaptation problem, or that
he must be faster because he is consistent. A small MAD can describe consistently slow laps.
No formal equivalence test or uncertainty interval for these consistency summaries was run.

Use {link('figures/04-consistency-comparison.png')} and
{link('figures/04-consistency-example.png')}. Above the equality diagonal means Toprak's
residual variation is greater. Panel scales may differ; label them clearly.

## 8. Race progress: does the late-race fade hypothesis fit?

### Method and reason

Use the first third of official race distance as “early” (`progress <= 1/3`) and the
last third as “late” (`progress > 2/3`). Lap 1 remains excluded. Require at least three
retained matched laps in each window. Calculate each window's median paired percentage gap:

`change_pp = median(late delta_pct) − median(early delta_pct)`

This is **percentage points**, not seconds or percent change relative to the original
gap. Positive = Toprak's relative gap worsened late; negative = it improved. A change
from +0.2% to +0.5% is +0.3 percentage points.

{table(['Outcome','WorldSBK','MotoGP'],[
 ['Eligible early/late races',s['worldsbk']['progress_races'],s['motogp']['progress_races']],
 ['Relative gap improved late',s['worldsbk']['late_improved'],s['motogp']['late_improved']],
 ['Relative gap worsened late',s['worldsbk']['late_worsened'],s['motogp']['late_worsened']],
 ['Median change across eligible races (pp)',f"{s['worldsbk']['median_change_pp']:+.3f}",f"{s['motogp']['median_change_pp']:+.3f}"]])}

WorldSBK Jerez Race 1 drops out of this comparison because only two early-window pairs
remain after the yellow-flag exclusions, although it still qualifies for overall pace.
This is why the early/late WorldSBK denominator is 12 rather than 13.

Examples: at Buriram Toprak's gap moves from **+0.107% early to −0.412% late**, a
**−0.519 pp** change (7 early/9 late pairs). At Austin it moves from **−0.123% to +0.145%**,
a **+0.268 pp** change (5/7 pairs). Both examples belong in the interpretation; do not
show only the direction that suits a hypothesis.

**Challenges:** a broad claim that Toprak consistently fades relative to Miller late in
MotoGP races. Nine of eleven included races move in the opposite direction.

**Does not disprove:** a physical tyre problem. These are relative gaps: Miller could
slow more while Toprak also slows. Fuel load, traffic, tyre choice, setup and exclusions
can affect the pattern. We did not measure rubber wear, tyre temperature or braking.
Do not write “nine races prove he manages tyres well.”

Use {link('figures/05-pace-retention-by-race.png')} for the sample and
{link('figures/05-progress-example.png')} for a teaching example. The example plot is the
first eligible race, not a race selected to represent every weekend.

## 9. Sectors: locate the time difference without inventing a mechanism

### Method and reason

Require all four sectors to be positive/finite for both riders on the same paired lap.
For each rider the four-sector sum must agree with the printed lap time within 0.005 s.
Missing/discrepant sectors are excluded from sector analysis without automatically
invalidating a valid whole-lap time. In the current paired sample, all 506 pairs pass
the sector-completeness check; earlier full-field extraction issues lie outside it.

For each race/sector use `mean(Toprak sector − teammate sector)` in seconds.
Use means here because the four mean sector differences add on an identical sample.
Four medians do not generally add. Sector percentages have different denominators and
also must not be added. The whole-lap and sector summaries can differ because one uses
medians and the other uses means.

Examples from the saved sector table:

{table(['Race','Sector','Pairs','Mean Toprak minus teammate (s)'],[
 [rid, row.sector,int(row.paired_laps),f'{row.mean_delta_s:+.4f}']
 for rid in ['motogp_2026_spa_race','motogp_2026_ger_race','motogp_2026_cze_race']
 for row in sector.loc[sector.race_id.eq(rid)].itertuples(index=False)])}

**Supports:** at Sachsenring, S2 has the largest mean time loss in seconds, approximately
+0.191 s per retained paired lap. At Brno, the mean gaps are negative in all four sectors.
These show that the location/direction of the gap varies by event.

**Does not establish:** that S2 is a braking weakness, or that a specific corner/exit
caused it. A sector includes multiple actions and possibly straights and corners. A
longer sector may accumulate a larger time loss. Verify the event's split locations
before naming corners, and consult percentages alongside seconds. We have not made a
verified cross-championship map of timing split boundaries.

Use {link('figures/06-sector-heatmaps.png')} and
{link('figures/06-sector-breakdown-example.png')}. Red means positive mean time loss,
not statistical significance. Numbered S1 at different circuits is not the same test.

## 10. Season pattern, weighting and uncertainty

### Why the weekend summary exists

WorldSBK can contribute two long races per weekend and MotoGP one. First calculate each
race's median paired gap, then average those race summaries within each weekend, then
average the weekend values within the championship. Each included weekend gets equal
weight. A WorldSBK weekend with only one eligible race uses that one race.

The estimator is the **mean of weekend averages of race-median paired percentage gaps**.
It is not the median of all laps, and is not a controlled comparison of championships.

### Bootstrap details

The notebook uses NumPy seed 2026 and 5,000 resamples, sampling whole weekend summaries
with replacement. Each draw contains the original number of weekends. It takes the
2.5th and 97.5th percentiles of the resampled means. Intervals are suppressed below
six weekends, a teaching guard rather than a reliability guarantee.

{table(['Series','Included weekends','Included races','Weekend mean gap (%)','Exploratory 95% bootstrap interval (%)'],[
 [series,s[series]['included_weekends'],s[series]['pace_races'],f"{s[series]['weekend_mean_pct']:+.3f}",f"[{s[series]['bootstrap_low_pct']:+.3f}, {s[series]['bootstrap_high_pct']:+.3f}]"] for series in ['worldsbk','motogp']])}

The WorldSBK interval stays below zero under this resampling method. The MotoGP interval
crosses zero. That supports a clear negative WorldSBK teammate-gap summary in the selected
sample, while the MotoGP average's direction is uncertain under the bootstrap assumptions.

**Do not conclude:** that MotoGP riders are statistically equivalent, that an interval
crossing zero proves no difference, or that the 95% bounds are a probability statement
about tyre causes. No equivalence margin/test or causal model was specified. We have
not estimated a dedicated interval for the difference between these two series summaries.

Resampling weekends avoids treating hundreds of correlated laps as independent races,
but assumes the included weekends are reasonable units for resampling. Circuit mix,
time dependence, selection and the small number of weekends limit generalisation. If
you treat these observed races as the entire finite population of interest, the summary
is descriptive; the bootstrap explores hypothetical resampling, not uncertainty in the
known recorded arithmetic itself.

Use {link('figures/07-season-pace.png')} to discuss chronological patterns. A line between
points does not measure performance between races. The pattern includes late positive
gaps at Sachsenring/Silverstone and negative gaps again at Spielberg/Motegi; do not
describe it as a simple steady learning curve. No formal chronological trend model or
within-circuit longitudinal adaptation test was fitted.

## 11. Hypothesis and claim decision guide

| Proposed claim | What the current evidence says | Safe conclusion | What is still needed |
|---|---|---|---|
| “His outcomes deteriorated in MotoGP.” | Wins/podiums and finishing distributions differ sharply in the collected long races. | Supported as a descriptive comparison with the stated scope. | No causal explanation follows automatically. |
| “He is always slower than Miller.” | Seven of eleven eligible race-median gaps favour Toprak. | Contradicted in this selected pace sample. | Broader samples/sensitivity for generalisation. |
| “He retained his WorldSBK teammate dominance.” | 17/17 joint finishes versus 6/12; pace summaries also differ. | Not supported by these operational measures. | Reference-rider strength still differs. |
| “He consistently fades late because he wears tyres out.” | Nine of eleven MotoGP relative early/late contrasts improve. | The predicted consistent relative fade is not observed. | Absolute trends for both riders, tyre history/temperature/wear and confounder controls. |
| “The Yamaha is the entire problem.” | Toprak is close to Miller on average, while both have modest results. | Compatible with shared constraints, not diagnostic of a sole machinery cause. | Other Yamaha race pace, experience/setup context, stronger machine benchmarks. |
| “His braking style is the problem.” | We have lap/sector patterns and event context, no brake pressure traces. | Unresolved mechanism; timing alone cannot test the technique directly. | Rider-specific brake/throttle/speed/lean telemetry or carefully attributed supporting evidence. |
| “Lower bike mass/higher speed caused his difficulties.” | No per-race actual bike+rider mass or corner-entry speed data in this pipeline. | Not tested. | Comparable mass definitions, measured operating speeds and a design separating these from other changes. |
| “His consistency collapsed.” | Residual-MAD summaries and counts are mixed. | A blanket collapse is not demonstrated by this metric. | Other measures, uncertainty and sensitivity; careful definition of consistency. |
| “He is improving throughout the year.” | Race gaps change direction over the collected calendar. | A simple monotonic improvement claim is not supported by the visual pattern alone. | Circuit/context controls and a specified trend model. |

Mass and speed are physically relevant: kinetic energy is `0.5 × mass × speed²`. But
that relationship alone is not an analysis of this rider's difficulties. Minimum legal
mass is not measured operating mass; speed-trap maximum is not corner-entry speed;
and energy is not a direct stopping-distance or tyre-wear model. No current numeric
mass/specification comparison has been verified for this reference. Verify any such
facts against the correct season's primary regulations/specifications before adding them.

No regression, machine-learning model, p-value fishing, formal equivalence test, tyre
degradation model, winner-relative lap-pace pipeline, or braking/sliding telemetry analysis
was used. Winner and other Yamaha **results** exist, but their full comparative lap-pace
analysis remains an extension. Do not claim those analyses were completed.

## 12. Figure selection and how to explain each finding

You have ten PNGs, but the article can use six to eight main figures. Prefer the results,
overall pace, consistency comparison, early/late comparison, sector heatmap and season
timeline. Add an individual race plot or sector breakdown when it explains something
the aggregate figure conceals. Keep the remaining figures in an appendix.

For each results subsection, write your own version of this sequence:

1. The question the figure answers.
2. The metric and the unit (seconds, percent, percentage points, or finish position).
3. The observed effect and its denominator, using a checked value from this reference.
4. An exception or counterexample visible in the same evidence.
5. One conclusion supported by the measurement and one relevant unresolved explanation.

Caption checklist: name riders/series, define one point/cell, show sign convention,
sample size and exclusions, identify the saved data/method, and link the official source
reports. Never write “Source: Google” or cite only this AI-produced reference.

The zero line means equality on the plotted measure. Confidence/uncertainty is not encoded
by a red cell or by how far a dot looks from zero. The pace scatter does not plot a separate
confidence interval for each race. The consistency diagonal is equality of variability,
not equality of speed.

## 13. Limits and useful next analyses

Selection excludes retirements and several incident-heavy races from pace, so that sample
may be more favourable than all starts. Weather is restricted, but traffic, setup, tyre
history and circuit mix are not controlled. Teammates differ in ability and experience.
Actual tyre choice is not matched in the baseline, and WorldSBK compounds are missing.
Same-lap matching does not guarantee the same race situation. Source parsing and the
incomplete flag feed add measurement/context limitations.

Useful future checks, clearly labelled as not yet performed: exclude all incident-affected
races entirely; compare like MotoGP compounds where known; vary completeness/window rules;
leave one weekend out; compare verified shared circuits/layouts; extend paired pace to the
fixed official winner and other Yamaha riders; obtain qualifying/grid data consistently;
and obtain a complete flag feed or rider telemetry if possible. Do not retroactively call
these sensitivity analyses completed until their outputs exist.

## 14. Reproduction and citation checklist

1. The source manifest and original PDFs establish where the measurements came from.
2. `extract_laps.py` produces the lap tables; `build_results.py` reads official classifications.
3. `review_context.py` encodes the documented reviewed exclusions for the frozen source set.
4. `run_notebooks.py` executes the code-only notebooks and saves tables/embedded graphs.
5. `make_writing_reference.py` refreshes this reference from those saved outputs.

Run with the project environment from {ROOT}. This reference does not overwrite your
article draft or author claim table. `input-hashes.json` records which output versions
these numbers describe. If an output changes, update captions and text together.

For applications/interviews, describe your real contribution accurately: checking sources,
understanding selection, interpreting results and writing the argument, with AI-assisted
collection, code and reference preparation. Follow your institution/application's own
disclosure requirements.

## Appendix A. Complete primary pace table

“R1/R2” labels come from the race ID; percentages use the teammate in that championship.
Coverage is relative to official distance after lap 1. Both percentage and second columns
are medians of their respective paired-lap measures.

{table(['Race ID','Circuit','Pairs','Coverage','Median gap (s)','Median gap (%)'],[
 [r.race_id,r.circuit,int(r.matched_laps),f'{100*r.coverage:.1f}%',f'{r.median_delta_s:+.4f}',f'{r.median_delta_pct:+.3f}%']
 for r in pace.sort_values(['series','race_date','race_id']).itertuples(index=False)])}

## Appendix B. Race-level early/late results

{table(['Race ID','Early n','Late n','Early gap (%)','Late gap (%)','Change (pp)'],[
 [r.race_id,int(r.early_n),int(r.late_n),f'{r.early_delta_pct:+.3f}',f'{r.late_delta_pct:+.3f}',f'{r.change_pp:+.3f}']
 for r in progress.sort_values(['series','race_date','race_id']).itertuples(index=False)])}

## Appendix C. Source navigation

The source ledger next to this document contains exact official report URLs, retrieval
timestamps, saved files and hashes. The report index below ties each sporting race to
its classification and timing source. The classification is page 1; incident/weather
evidence and lap page references are in the linked race-evidence files and original lap rows.

'''
    manifest=pd.read_csv(ROOT/'sources.csv',dtype=str,keep_default_na=False)
    used_files=set(results.source_file)
    used_lap_files=set(pd.read_csv(ROOT/'working/laps.csv',usecols=['source_id','source_file']).query('source_id in @races.source_id').source_file)
    used_files |= used_lap_files
    # Initial segments were considered when identifying restarted sporting races,
    # even though they do not enter the final-classification/pace tables separately.
    review_inventory = pd.read_csv(ROOT/'working/race-review.csv')
    initial = review_inventory.loc[review_inventory.session.isin(['race2_red_flag','race_part1'])]
    used_files.update(initial.classification_source_file)
    inventory_laps = pd.read_csv(ROOT/'working/laps.csv',usecols=['source_id','source_file'])
    used_files.update(inventory_laps.loc[inventory_laps.source_id.isin(initial.source_id)].source_file)
    ledger=manifest.loc[manifest.filename.isin(used_files)&manifest.source_kind.eq('official')&manifest.sha256.ne('')].drop_duplicates(['filename','sha256'])
    # Multiple attempts can differ only in status; keep one retrieval per saved version.
    ledger=ledger.sort_values('retrieved_at_utc').drop_duplicates(['filename','sha256'])
    ledger=ledger[['source_id','source_url','retrieved_at_utc','filename','sha256','document_type']]
    assert used_files.issubset(set(ledger.filename)), 'An input report lacks official provenance.'
    ledger.to_csv(DEST/'source-ledger.csv',index=False)
    source_rows=[]
    for r in races.sort_values(['series','race_date','race_id']).itertuples(index=False):
        cl=results.loc[results.race_id.eq(r.race_id)].source_file.iloc[0]
        url=ledger.loc[ledger.filename.eq(cl)].source_url.iloc[0]
        source_rows.append([r.race_id,r.race_date,f'[Official classification]({url})',r.source_id,
                            f'[Review]({A / "race-evidence" / (r.race_id+".md")})'])
    text+=table(['Race','Date','Classification URL','Timing source ID','Evidence'],source_rows)
    text+='\n\nFor incident-specific claims, consult the full context review rather than treating an omitted row in a summary chart as evidence of no incident.\n'
    (DEST/'TOPRAK_WRITING_REFERENCE.md').write_text(text)
    print('Reference:',DEST/'TOPRAK_WRITING_REFERENCE.md')
    print('Words:',len(text.split()),'| official reports in source ledger:',len(ledger))


if __name__=='__main__':
    run()

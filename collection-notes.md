# First collection: 24 October 2026

Follow-up: the first archive contained only the red-flagged segment of WorldSBK Portimao Race 2. Extraction exposed the missing restart report at the official `/103/` resource, which is now saved separately. The current archive contains 61 official race PDFs. See `extraction-status.md` and `START_HERE.md` for the current data-readiness status.

The original reports are saved; no lap times or performance metrics have been calculated.

| Collection | Official files saved | Coverage |
|---|---:|---|
| WorldSBK 2025 | 24 | Race 1 and Race 2 at all 12 queued rounds |
| MotoGP 2026 | 36 | Classification and lap analysis at 17 queued events, plus Barcelona Part 2 |

The 60 official reports total 724 PDF pages. This count describes the archive, not a verified number of usable race laps.

## Barcelona needs a restart decision

The standard MotoGP Barcelona `/RAC/` documents say **GRAND PRIX PART 1**. They are not the final classification. Additional `/RAC2/` documents say **GRAND PRIX PART 2**, and those are saved too. All four files remain flagged for review. Keep the parts separate; do not concatenate their lap numbers or use Part 1 finishing positions as the final race result. The interrupted event is not eligible for a pilot that requires uninterrupted races.

## Retrieval fixes and optional mirrors

Austin's official 2026 resource code is `USA`. The initial `AME` requests returned 404; those attempts remain in `sources.csv` for transparency. Both official files now download successfully.

The optional Motorpoint Jerez mirror returned 403. There is no need to bypass it: official Jerez classification and analysis PDFs are saved. The optional MGP Austin mirror downloaded and remains explicitly labelled as a third-party copy; it does not count as another race.

## Verification done

All 60 official files passed PDF parsing and expected year/circuit/series checks. The four Barcelona files retain the restart review flag. Sample full-document checks confirmed Toprak, van der Mark and lap-analysis tables in the WorldSBK Misano/Balaton Race 2 packets, and Toprak, Miller and sector tables in MotoGP Jerez/Balaton analysis reports. This is not a full audit of every rider entry or lap.

Eight automated tests cover HTML/truncated-download rejection, missing-source logging, session mismatches including Sprints/restarts, safe reuse, local file modification detection, revision preservation and the status inventory. A real rerun also reused the saved reports successfully.

## Next step

Lap extraction has now been completed across the archive, with validation issues retained for review. Follow START_HERE.md to review sources, missing values and race context. Do not infer braking pressure, sliding or physical tyre wear from lap/sector timing alone.

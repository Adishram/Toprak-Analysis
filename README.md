# Toprak: collect the evidence first

**Start with [START_HERE.md](START_HERE.md) for the guided analysis session.** Lap extraction is now available: 17,859 full-field rows and 2,424 focus-rider rows. Run `python3 extract_laps.py` to reproduce the tables. Review `extraction-status.md` before using them. Race conditions, incidents and braking-sector mappings still need review; no performance statistics have been calculated.

This project downloads original public timing PDFs for WorldSBK 2025 and MotoGP 2026. It records exact URLs, retrieval times, checksums, errors and basic document identity checks. It calculates no performance metrics.

First collection completed on 24 October 2026: **60 official PDFs saved** (24 WorldSBK race packets and 36 MotoGP classification/analysis PDFs, including Barcelona Parts 1 and 2). One additional Austin mirror is saved separately. The optional Jerez mirror returned HTTP 403; both official Jerez documents are already saved. All eight automated tests passed. See `collection-notes.md` for the remaining review point.

**Follow-up correction:** extraction revealed that the initial Portimao Race 2 packet was its red-flagged segment. Its separate restart packet is now saved, bringing the archive to **61 official race PDFs**. There are now 16 passing tests across collection and extraction. A Brembo 2025 Misano reference card is stored separately in `references/`; it is circuit context, not rider telemetry.

## Run it

Open a terminal in this folder. Install the PDF reader once:

```sh
python3 -m pip install -r requirements.txt
```

Collect the queued official reports:

```sh
python3 collect.py
```

Rerun the same command safely: saved PDFs are checked and reused. Open `collection-status.md` to see what succeeded and what needs attention. A failed link is a missing source, not proof that a race did not happen.

Useful alternatives:

```sh
python3 collect.py --list
python3 collect.py --series worldsbk
python3 collect.py --series motogp
python3 collect.py --source wsbk2025_hun_race2_complete
python3 collect.py --include-mirrors
python3 collect.py --refresh
python3 -m unittest discover -s tests -v
```

`--include-mirrors` also downloads the explicitly labelled Motorpoint and MGP copies. It never treats those websites as official hosts. `--refresh` checks for publisher revisions and preserves earlier copies separately. Run only one collector instance at a time.

## What you get

- `config/reports.csv`: editable download queue. `pattern_candidate` means a URL constructed from the publisher's report pattern, not a verified link. `located_link` means the exact URL was found during source research. Both still require checking.
- `raw/`: original PDFs, named by source ID and SHA-256 checksum; saved read-only. Do not edit them.
- `sources.csv`: append-only log of every attempt, including failures and original retrieval dates for reused files.
- `working/`: extracted first-page text to make document checks easier. This is not a lap dataset.
- `collection-status.md`: latest status for every queued source, including those not yet attempted.

The queue covers 24 WorldSBK Race 1/2 sessions and 17 MotoGP Sunday events through Mandalika, with two extra reports for Barcelona Part 2, plus two optional mirrors. Confirm event participation against classification/entry reports before treating this as a complete rider-season dataset. MotoGP Sprints and the WorldSBK Superpole race are excluded. Silverstone remains in the MotoGP season collection but is not a matched 2025 WorldSBK circuit. Entry lists and race-control detail must be checked before analysis.

This version automates retrieval from a transparent queue. It does not discover every new event, repair changed publisher URLs automatically, bypass access restrictions, or run on a schedule. New URLs can be added to the CSV. A PDF check requires the expected year, circuit token, series and race label on its first page; inspect any `review` result. Passing this check does not certify the entire report or its completeness.

MotoGP labels the Sunday session `GRAND PRIX`; the checker recognizes that heading next to the classification/analysis title. Restarted races remain flagged even when the correct documents have downloaded. Exit code 1 means a source failed or needs review; check the status file rather than assuming the entire run failed.

## Scope before analysis

Research question: How did Toprak's performance relative to his teammate and the leading riders differ between his final WorldSBK season and his MotoGP rookie season?

Collect whole-field reports so we retain Toprak, Michael van der Mark in WorldSBK 2025, Jack Miller in MotoGP 2026, other Yamaha riders and leading riders. Verify teammate entries per event. Keep wet races, DNFs, incidents and slow laps in the archive; eligibility decisions belong in a separate analysis table. Teammate comparisons provide context but cannot isolate the effect of machinery by themselves.

Public timing reports can support lap/sector times, finishing results and reported speed-trap measurements. They do not by themselves provide continuous brake pressure, throttle, corner-exit acceleration, wheel slip or physical tyre wear. Do not label timing trends as measured telemetry. No conclusion about why Toprak is slower is preselected.

Extraction has been run across the saved timing reports. The next stage is to review the extracted records and race context using START_HERE.md. Statistical performance comparisons wait until that review is complete.

## Source discovery references

- [WorldSBK results portal](https://www.worldsbk.com/en/results%20statistics)
- [WorldSBK 2025 calendar announcement](https://www.worldsbk.com/en/news/2024/10/11/2025-worldsbk-calendar-revealed-new-dates-unveiled-for-fan-favourite-circuits/961037)
- [MotoGP results portal](https://www.motogp.com/en/gp-results)
- [MotoGP calendar](https://www.motogp.com/en/calendar)
- [Balaton 2025 Race 2 packet](https://resources.worldsbk.com/files/results/2025/HUN/SBK/003/ALL/AllPdfs.pdf?version=df76410c5e8733feb74a3045c1fd2813)
- [Most 2025 Race 1 packet](https://resources.worldsbk.com/files/results/2025/CZE/SBK/001/ALL/AllPdfs.pdf?version=ad5ac239c6008e65a4bf10eb02b148c8)

Keep downloaded reports local; publisher rights and reuse conditions still apply. `raw/` and extracted working text are excluded from Git by default. You can publish your code and original analysis separately after checking source terms.

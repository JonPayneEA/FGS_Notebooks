# Decisions

What was decided, why, and whether it still holds. The **source** column says where the reason is written: a pull request (PR), a file and line, or a document. **Inferred** means the code shows the decision and I worked out the reason. "Reason not recorded" goes on the question list at the end. Dates are when the change was merged.

## How the pipeline is built

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D01 | Write a statement's shapes first and the statement last | 14 Oct 2026 | A failure half way is tried again in full on the next run | Writing the statement first | 01, 02 | Yes | `README.md`, "How re-runs stay safe"; PR 1 |
| D02 | Keep each statement's overlaps as first worked out. Never recompute on a schedule | 19 Oct 2026 | It records what was advised at the time. The recompute also ran past two hours | Weekly recompute | 07, Master_weekly, Master_quarterly | Yes | PR 11 |
| D03 | Masters call jobs in order. Steps in polling fail alone | Reason part recorded | One broken feed must not stop the rest during a flood | One long notebook | Master_polling | Yes, but see [SCHEDULING.md](SCHEDULING.md) | Header of `master/Master_polling.ipynb` |
| D04 | Use the Schedule button, with the workflow file as an alternative | 14 Oct 2026 | The button was thought to need no extra rights | Databricks Jobs only | All masters | In doubt. The button makes a job | `workflows/scheduling_guide.md` |
| D05 | Poll every 15 minutes | 19 Oct 2026 | The EA feeds refresh at that rate | 30 minutes | Master_polling | Yes | PR 16 |
| D06 | Ask for the forecast only from 09:00 to 23:00 UTC | Not recorded | Reason not recorded | | 01 | In doubt. An overnight re-issue waits | `config.py:205` |
| D07 | Install missing packages in the notebook | 15 Oct 2026 | Serverless compute starts without them | A cluster library | 03, 05, 06, 07 and others | In doubt. No version is fixed | PR 6 |
| D08 | Do not cache tables in memory | 15 Oct 2026 | Serverless compute refuses it | Caching | 13, 14, 18, 19 | Yes | PR 9 |
| D09 | Refuse a refresh that returns too few rows | Not recorded | A cut-short download must not replace a good table (inferred) | Trusting the reply | 03, 04, 05, 41, 42 | Yes. Extend it to 11 and 31 | `config.py:349`, `config.py:389` |
| D10 | Hold address-level data in a restricted schema | 28 Oct 2026 | Address data is licensed and sensitive | One schema | 17, 27, 28, 31 to 35, 37 | Yes | `docs/EXPOSURE_AND_RISK_GRID_PLAN.md:64` |
| D11 | Put the exit line in its own cell | 28 Oct 2026 | An interactive run otherwise hides the checks | | 29 to 44 | Yes | PR 75 |
| D12 | Record sources in `data_sources` and long runs in `job_runs` | 8 Dec 2026 | The app can show how old data is | | 03, 04, 05, 30, 33 to 35, 39 to 44 | Yes | PR 126, PR 129 |

## The forecast

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D13 | Use the risk area shapes, not the area of concern map | 14 Oct 2026 | The risk shapes carry their own day, source and level | Area of concern shapes, kept as a switch | 07, 14 | Yes | `config.py:224`; `README.md` |
| D14 | A warning area counts at 25 per cent cover | Not recorded | Reason not recorded | | 07 | Not known | `config.py:285` |
| D15 | Widen coastal lines by 1,000 m | 20 Oct 2026 | A line drawn offshore misses the land beside it | Exact line | 07 | Yes | PR 22; `config.py:296` |
| D16 | A coastal alert area under the forecast brings in its warning areas | 20 Oct 2026 | Even a widened line may not reach them | | 07 | Yes. Until fault W8 was fixed it worked on day one only | `utils/geo.py:63`; PR 24 |
| D17 | Work out risk words from a table of our own | 14 Oct 2026 | The API gives positions, not words | | 01, 02 | In doubt since the 2026 change | `utils/helpers.py:33` |
| D18 | Compare a statement with the one before it by number | 15 Oct 2026 | Reason not recorded | Comparing versions of one statement | 18 | Partly. An amendment is not compared with itself | PR 7; job 18 |
| D19 | Store a comparison even when nothing changed | 16 Oct 2026 | "Nothing changed" and "not run" must look different | | 18 | Yes | PR 10 |

## Warnings

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D20 | Keep an add-only log of warnings | 14 Oct 2026 | The feed shows only the present | | 11 | Yes | `README.md`, "Starting over" |
| D21 | Treat an empty feed as a quiet day | 14 Oct 2026 | The last warnings must be able to close | Refusing an empty reply | 11 | In doubt for a cut-short reply | `jobs/11_flood_warnings_ingest.ipynb:395` |
| D22 | Give each log row a number made from its content | Not recorded | A repeated run cannot add a row twice (inferred) | A random number | 11 | In doubt. It hides a warning that returns | `jobs/11_flood_warnings_ingest.ipynb:531` |
| D23 | Load the message history once and extend it from the log | 21 Oct 2026 | A scheduled run needs no file | Loading it each time | 25 | Yes | PR 27 |
| D24 | Ask whether a warning was under a forecast shape, not whether the forecast was right | 22 Oct 2026 | Reason not recorded. A verification job came first and was replaced the same day | Verification scores | 26 | Yes | PR 28, PR 29 |

## Gauges and thresholds

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D25 | Hold a live table and an archive, joined by a view. The archive wins | 19 Oct 2026 | The archive is late but complete | Archive only | 10, 23 | Yes | PR 13 |
| D26 | A failure of live readings does not fail the run | 19 Oct 2026 | It must not raise the alarm meant for the forecast | | Master_polling, 22 | Yes | PR 16 |
| D27 | Match the mapping file on station and parameter | 22 Oct 2026 | Station alone gave wrong gauges (inferred) | Station only | 16 | Yes | PR 30 |
| D28 | Keep the matched rows of the import list, and drop a line only when it is marked FALSE | 23 Oct 2026 | The list says which series are wanted | | 16 | Yes | PR 40, PR 46 |
| D29 | Take mALD and mASD as the same datum | 26 Oct 2026 | Your decision for this data, by the code's own note | Treating them as different | 28 | Yes, as long as you still agree | `utils/threshold_link.py:157`; PR 59 |
| D30 | Take a bare "m" as any datum when nothing better matches | 26 Oct 2026 | Many measures name no datum. PR 57 allowed it for mALD only. PR 59 widened it to mAOD | Leaving them unlinked | 28 | **In doubt.** Fault W3 | PR 57, PR 59 |
| D31 | Take a gauge zero of exactly 0 as not set | 27 Oct 2026 | A true zero is unlikely, and would leave a value in the wrong datum | Trusting it | 28 | Yes | PR 61 |

## Exposure

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D32 | Points first, grid second | 28 Oct 2026 | Totals from points are exact to the address. The grid is for maps and scores | Grid only | 33, 34, 35 | Yes | PR 64 |
| D33 | Share each output area's people equally among its addresses | 28 Oct 2026 | No home marker without AddressBase | Waiting for access | 33 | Until a home marker arrives | `docs/EXPOSURE_AND_RISK_GRID_PLAN.md` |
| D34 | England only | 28 Oct 2026 | The flood maps and warning areas are English | | 29 to 35 | Yes | PR 64 |
| D35 | Paint flood bands at 10 m | 28 Oct 2026 | Within 7 m of the true edge, by the code's note | Exact shapes, which are slow | 30 | Yes | `config.py:398` |
| D36 | Interim sites from three sources | 28 Oct 2026 | AddressBase access is not granted | Waiting | 31 | Until access | PR 82; `UPCOMING.md` |
| D37 | Leave out solar and wind farms, and merge hospital records within 300 m | 28 Oct 2026 | They inflated the count. One hospital had many records | | 31 | Yes | PR 87 |
| D38 | Use the November 2025 flood map, not the latest | 4 Dec 2026 | The latest delivery is incomplete: 28 files against 83 | `LATEST` | 30, 39 | Until a full delivery. Nobody is told when | PR 124 |
| D39 | Always resume job 33, never rebuild | 30 Oct 2026 | A full rebuild failed on serverless compute | `resume = no` | Master_exposure | **In doubt.** Fault W1 | `master/Master_exposure.ipynb:48`; PR 112 |
| D40 | Score weights of 0.4 people, 0.3 vulnerability, 0.3 sites | 28 Oct 2026 | Reason not recorded. The plan calls the score adjustable | | 34, 35 | Not known | `config.py:422` |
| D41 | Leave surface water out of the score | 28 Oct 2026 | Warning areas are for rivers and the sea | Including it | 34, 35 | Yes | `config.py:423` |
| D42 | Flood bands by area in the open schema | 3 Dec 2026 | They hold no address data (inferred) | Restricted | 39 | Yes | PR 116 |

## Rapid flood guidance

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D43 | Count people under every polygon, valid or not | 29 Oct 2026 | The polygons of past updates had all expired, so nothing was counted | Valid ones only | 37 | Yes. The valid mark now follows the update | PR 106 |
| D44 | Record a check on every run | 30 Oct 2026 | Silence and failure must look different | | 36 | Yes | PR 110 |
| D45 | An uncounted update is information, not a warning | 30 Oct 2026 | A side feature must not raise the banner across the app | | 22 | Yes | PR 109 |

## Products, rain and money

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D46 | Briefings are drafts. Nothing is sent | 15 Oct 2026 | A person must read each one (inferred) | Sending | 20, 24 | Yes | PR 7; job 20 |
| D47 | Draft for any forecast risk, even Very Low | 20 Oct 2026 | Reason not recorded | Higher risks only | 20 | Not known | PR 20; `config.py:240` |
| D48 | Draft too where a warning is in force and no risk is forecast | 3 Dec 2026 | A warning matters whatever the forecast says (inferred) | | 20 | Yes | PR 115 |
| D49 | High band chance of 4 per cent | 29 Oct 2026 | Most homes in the band sit nearer 3.3 than 10 | 5 per cent | 38, app | A judgement. Needs an economist | PR 108 |
| D50 | Never overwrite an assumption someone set | 29 Oct 2026 | People own those values | | 38 | Yes | PR 105; header of job 38 |
| D51 | Rain normals from HadUK-Grid, 1991 to 2020 | 11 Dec 2026 | A long, even record. The gauges are too short (inferred) | Gauge records | 44 | Yes | PR 143 |
| D52 | Weekly run keeps going if the forum or authority load fails | 9 Dec 2026 | The ONS names were not yet confirmed | Failing | Master_weekly | **Should end.** It was marked "for now" | `master/Master_weekly.ipynb:193`; PR 131 |

## The pilot, a proof of concept

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D53 | Gauges first, radar to fill gaps | 23 Dec 2026 | A test put the gauges ahead, by the job's note | Radar first | 48 | Yes, as a trial | Header of job 48 |
| D54 | Build Cumbria first | 23 Dec 2026 | Reason not recorded | All England | 46, 47, 48 | Yes, as a trial | `CATCHMENT_PILOT` in `config.py` |

## Answers from the owner, 24 December 2026

These settle questions the review raised. The source for each is the owner's reply during the review.

| No. | Decision | Date | Why | Rejected | Affects | Holds? | Source |
|---|---|---|---|---|---|---|---|
| D55 | Leave the matching of a bare "m" as it is | 24 Dec 2026 | Practice differs between areas | Converting first | 28 | Yes. The risk in W3 stays | Owner |
| D56 | When a fix changes past figures, leave forecasts as issued and rebuild tables worked out from them | 24 Dec 2026 | Keeps the record of what was advised | Rewriting forecasts | All | Yes | Owner |
| D57 | Ask for the forecast from 09:00 to 23:00 UTC only | 24 Dec 2026 | The statement is not re-issued overnight | All night | 01 | Yes. Settles D06 and closes F15 | Owner |
| D58 | Compare an amended statement with its own first version | 24 Dec 2026 | "What changed" should show a change within the day | Only the statement before | 18 | Yes, beside the comparison with the statement before (D18) | Owner |
| D59 | Draft briefings from Low risk upwards | 24 Dec 2026 | Very Low is not worth a draft | Any risk | 20, 24 | Yes. Replaces D47 | Owner |
| D60 | Test the forecast from both sides: warnings it missed, and polygons that came to nothing | 24 Dec 2026 | To see how effective the statement is as a forecast | Coverage alone | 26, 49 | Yes. Completes D24 | Owner |
| D61 | Treat jobs 45 to 48 as a proof of concept, on the open Met Office data | 24 Dec 2026 | The publisher offers that data for research and evaluation | Waiting for a supported feed | 45 to 48 | Yes. Look again if people come to rely on it | Owner |
| D62 | Run jobs 45, 47 and 48 every hour on a schedule of their own | 24 Dec 2026 | The trial must not slow or fail the live run | Adding them to the polling master | 45, 47, 48 | Yes, while the trial lasts | Owner |

**Provisional numbers.** Two settings were never based on evidence. The 25 per cent cover rule (D14) was made up. The score weights (D40) were suggested by Claude and not checked by anyone with flood expertise. Cumbria (D54) was also Claude's suggestion, and the pilot has no agreed test of success. Treat all three as open.

## Questions this leaves

1. D14: job 49 ran on the full record on 24 December 2026. Rules of 50 and 75 per cent gave nearly the same picture as 25, so the choice matters little. Lower values were not tried.
2. D40: who with flood expertise should set the score weights?
3. D54: what would make the pilot a success? Suggested: a hydrologist accepts the outlines, the rain estimate is close to gauges left out of it, and a forecaster says it would have helped in a past flood.

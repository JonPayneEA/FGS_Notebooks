# Review

What is wrong, how sure I am, and what to do. Read on 24 December 2026 from `main` at `c2c2fec`. The findings describe `main` as it was then. Some have since been fixed on branches: [Proposed changes](#proposed-changes) says which.

**What was done.** I read every notebook, helper, setting, master and existing document, the pull request history, and the app's data code. I ran the tests and small local proofs using the repository's own functions on made-up rows. **I did not run anything on Databricks and have seen none of your tables.** Where a finding needs your data to size it, there is a query. I ran each query on tiny made-up tables in local Spark, to check it parses and finds what it should.

**Proved** means I ran the code or the code admits no other reading. **Suspected** means it depends on something I could not see. I tried to disprove each high finding first, and say how.

**Tests on `main`:** 385 passed, 3 skipped, 0 failed, in a clean Python 3.13 environment.

## The ones that matter most

| ID | In a sentence | Severity | |
|---|---|---|---|
| W2 | People counts for rapid flood guidance freeze at the first version of each update | High | Proved |
| W1 | "Full rebuild" of the exposure figures rebuilds nothing | High | Proved |
| F1 | Flood warnings wait behind steps that may take 43 minutes. A normal run takes about 5 minutes | Medium | Proved from the limits |
| W6 | One late archive file loses a day of river readings | High | Proved |
| W8 | Coastal warning areas linked by alert area appear on the first forecast day only | High | Proved |
| W5 | A warning that flickers in the feed is recorded as ended | High | Proved |
| W4 | A failed source empties part of the critical sites table and reports success | High | Proved |
| W3 | Some river thresholds may be compared in the wrong datum | High | Mechanism proved, extent not known |

There are no critical findings. None of these sends a false message to the public, because nothing here sends messages.

## 1. Figures that may be wrong

### W1. The exposure "full rebuild" rebuilds nothing

- **High. Proved by reading.** `master/Master_exposure.ipynb:99`, `jobs/33_build_address_points.ipynb:188`.
- **What happens.** With `from_step` 33 the master runs job 33 with `resume = yes`. Job 33 skips each tile that has rows in the table. After the first full build every tile has rows. The job does nothing and returns success. Jobs 34 and 35 then rebuild from the old addresses.
- **To whom.** Anyone who loads a new address list, Census table or flood map and trusts the result.
- **Trigger.** Load a new NaFRA2 snapshot, run job 30, run `Master_exposure` from 33.
- **Tried to disprove.** The master's own notes say `resume = no` is not offered because it failed on serverless compute (line 49). So the only route offered is the one that does nothing.
- **Fix.** Record which inputs each tile was built from. Rebuild a tile when they differ, replacing its rows one tile at a time.
- **Size** M. **Behaviour changes:** yes. Figures will move, by design.

### W2. Rapid flood guidance counts freeze

- **High. Proved by reading.** `jobs/37_rfg_exposure.ipynb:101`, `jobs/37_rfg_exposure.ipynb:102`, `utils/rfg.py:101`.
- **What happens.** Job 36 replaces the polygons when an update is revised under the same number. Job 37 leaves out any update number it has already counted. The people, constituencies, areas and sites stay as first counted. So does `is_valid`, the mark that says a polygon is in force. The app's "still valid" total uses that mark from the exposure table (`helpers.R:1907` in the app).
- **To whom.** Someone reading the Rapid Flood Guidance page during a fast surface water event.
- **Trigger.** An update is issued, counted, then revised or marked no longer valid.
- **Tried to disprove.** Pull request 106 records that polygons do lose their valid mark after the event. The function's own notes say a revised update keeps its number. I have not seen a live case.
- **Fix.** Count again when `last_updated` differs from the one counted. Refresh `is_valid` on every run.
- **Size** S. **Behaviour changes:** yes.
- **Check it now:**

```sql
SELECT p.update_key, p.polygon_key, p.is_valid AS now_valid, e.is_valid AS counted_as_valid
FROM prd_dash_lab.flood_forecasting_unrestricted.rfg_polygons p
JOIN prd_dash_lab.flood_forecasting_restricted.rfg_polygon_exposure e USING (polygon_key)
WHERE p.is_valid <> e.is_valid;
```

### W3. A threshold in one datum compared with a level in another

- **High if it affects many links. The mechanism is proved, the extent is not known.** `utils/threshold_link.py:257` to `utils/threshold_link.py:266`.
- **What happens.** A threshold given in metres above sea level (mAOD) is matched to a measure whose unit is a bare "m", with no conversion. That match is taken before the code tries a measure it could convert. In a test, a threshold of 27.28 mAOD at a gauge whose zero is 26.0 was linked to the bare "m" measure as 27.28. The river there would read about 1 m.
- **To whom.** Anyone reading River and Tidal Levels. The river looks safely below its warning level when it may be over it.
- **Tried to disprove.** Pull request 59 chose this on purpose. It is right where the bare "m" measure really is in mAOD. Nothing checks which. The row carries `unit_match = alias`, but the app marks only `converted` rows.
- **Fix.** For mAOD, try a conversion first. Use a bare "m" only when the readings are near the threshold. Otherwise leave it unlinked.
- **Size** S. **Behaviour changes:** yes.
- **Check it now.** Rows here with a large value beside small readings are wrong:

```sql
SELECT t.target_area, t.type, t.unit, t.value, t.value_in_measure_unit, t.unit_name, l.value AS latest_reading
FROM prd_dash_lab.flood_forecasting_restricted.ea_fw_threshold_gauge_links t
LEFT JOIN prd_dash_lab.flood_forecasting_unrestricted.ea_rt_latest l USING (measure_uri)
WHERE t.unit_match = 'alias' AND lower(t.unit) LIKE '%aod%'
ORDER BY t.value_in_measure_unit - l.value DESC;
```

### W4. A failed source leaves a hole in critical sites

- **High. Proved by reading.** `jobs/31_build_critical_sites.ipynb:174`, `:228`, `:265`, `:288`, `:333`.
- **What happens.** Schools, NHS sites and OpenStreetMap are fetched one by one. If one fails, the error is noted and the build goes on without it. The table is then replaced. The saved copy of that source is used only when someone switches the source off, not when it fails. The job returns "success".
- **To whom.** Anyone reading Sites at risk or a site count. "No schools" would look like good news.
- **Trigger.** The schools download is unavailable on the day.
- **Tried to disprove.** The job stops only if every source fails (line 288). There is no check on row counts. It does print the failure.
- **Fix.** On failure use the saved copy and say so. Refuse to replace the table if any group falls by more than a tenth.
- **Size** S. **Behaviour changes:** only when a source fails.

### W5. A warning that leaves the feed and returns is recorded as ended

- **High. Proved by running.** `jobs/11_flood_warnings_ingest.ipynb:531`.
- **What happens.** Each log row's number is made from the area, the kind of change and the warning's own times. A warning that drops out for one poll and comes back unchanged gets the number it had when it was new. The log refuses it as a repeat. The history then shows it closed while it is in force. In the test, `utils/warning_history.py` ended the episode at the gap even when the return was logged.
- **To whom.** Warning history, coverage and timing. `flood_warnings_current` is right.
- **Trigger.** One incomplete reply from the feed. See F2.
- **Tried to disprove.** If any of the warning's times changes on return, a new number is made and the log is right.
- **Fix.** Add the time of the poll to the number for a return. Teach the history to join two spells with the same start.
- **Size** M. **Behaviour changes:** yes. Past rows stay as they are, but episodes are rebuilt from them.

### W6. One late file loses a day of readings

- **High. Proved by reading.** `jobs/10_ea_rt_daily_archive.ipynb:140`, `:158`, `:254`.
- **What happens.** Job 10 asks only for yesterday. If the file is not there it stops with `no_file`. The next night it asks for the next day. When that lands, it deletes every live row **up to and including** that day, which takes the missing day with it. That day is then in neither table.
- **To whom.** Hydrometrics, rain totals, threshold timing. A flood peak can vanish.
- **Trigger.** The archive file is late by an hour on one night.
- **Tried to disprove.** Job 08 can fetch it again for about 30 days, but nothing says it is needed: no health check looks for gaps. The advice to "re-run later" in the README and guide works only before midnight UTC.
- **Fix.** Each night, load every missing day in the last 28. Delete live rows only for days the archive holds.
- **Size** S. **Behaviour changes:** yes, for the better.
- **Check it now.** Any row returned is a missing day. Those under 30 days old can still be saved with job 08:

```sql
WITH d AS (SELECT DISTINCT reading_date FROM prd_dash_lab.flood_forecasting_unrestricted.ea_rt_readings_bronze)
SELECT day FROM (SELECT explode(sequence((SELECT min(reading_date) FROM d), current_date() - 2)) AS day)
WHERE day NOT IN (SELECT reading_date FROM d) ORDER BY day;
```

### W7. No flood map reads as no flood risk

- **Medium. Proved by reading.** `utils/address_points.py:85` to `utils/address_points.py:99`.
- **What happens.** If a tile's flood file is missing, every address in it is given band 0, "none". The comment says a missing file means no hazard. It can also mean nobody loaded it. Surface water has to be chosen by hand in job 30. If it never was, every surface water count is zero.
- **To whom.** Target Area and Coverage gaps.
- **Fix.** Compare with the list of tiles job 30 finished. Stop, or store blank, when one is missing.
- **Size** S. **Behaviour changes:** only when a file is missing.
- **Check it now.** Zero here means surface water was never loaded:

```sql
SELECT source, COUNT(*) AS cells FROM prd_dash_lab.flood_forecasting_unrestricted.hazard_cells_100m GROUP BY source;
```

### W8. Linked coastal warning areas appear on day one only

- **High. Proved by running.** `utils/geo.py:63` to `utils/geo.py:104`, called at `jobs/07_compute_intersections.ipynb:562`.
- **What happens.** When a coastal shape covers an alert area, its warning areas are added too. The check for "already added" looks at the shape and the area, not the day. A shape in force for three days gets its linked warning areas on the first only.
- **To whom.** Overview for days two onward, the briefing drafts, and Warnings vs FGS.
- **Trigger.** Any coastal shape lasting more than one day.
- **Tried to disprove.** Areas the shape touches directly are right on every day. Only linked ones are lost. The tests in `tests/test_geo.py` do not set a day, so they cannot catch it.
- **Fix.** Add the day to the check.
- **Size** S. **Behaviour changes:** yes, for new statements. Old ones need a decision, because history is kept as issued (decision D02).

### W9. The latest forecast may be yesterday's

- **Medium. Proved by reading.** `jobs/19_constituency_flood_situation.ipynb:212`, `jobs/14_fgs_constituency_contacts.ipynb:111`.
- **What happens.** The situation uses the latest statement whatever its age. Until a new one arrives, its first day is in the past and can be the "worst day".
- **To whom.** Someone reading the Constituency situation, or a draft briefing, before mid-morning.
- **Fix.** Leave out days before today, or mark them.
- **Size** S. **Behaviour changes:** yes.

### W10. The words for impact changed in 2026

- **Medium. Suspected.** `utils/helpers.py:37`.
- **What happens.** We hold positions from 1 to 4 and supply our own words: Minor, Moderate, Significant, Extreme. Statements published up to May 2026 use Minimal, Minor, Significant and Severe. One from November 2026 uses our words. So an old statement stored here may show a word its authors did not use. Seen in search extracts of the published PDFs, not opened.
- **Fix.** Compare one statement from January 2026 with its PDF. If they differ, choose the words by date. Check `RISK_MATRIX` against the current guide too: the code asks for that check and nobody records having made it.
- **Size** S. **Behaviour changes:** yes, for old statements.

### W11. Timing is judged for one area per gauge

- **Medium. Proved by running.** `utils/fw_timing.py:67` to `utils/fw_timing.py:78`.
- **What happens.** A gauge that serves several warning areas is compared with the first one's warnings only. It also takes the lowest threshold among them.
- **To whom.** Whoever reads `ea_fw_timing_validation`. No page shows it.
- **Fix.** One comparison for each gauge and area. **Size** S. **Behaviour changes:** yes.

### W12. Warning times may be an hour out in summer

- **Medium. Suspected.** `jobs/11_flood_warnings_ingest.ipynb:246`.
- **What happens.** The feed gives times with no zone. The code takes them as UTC. The publisher's page does not say. If they are local time, every summer time is an hour late.
- **Fix.** Compare one warning issued in British Summer Time with the website. The message history file may settle it today. **Size** S. **Behaviour changes:** only if it is true.

### Smaller ones

| ID | What | Where | Severity |
|---|---|---|---|
| W13 | An amended statement is never compared with its own first version. "What changed" misses the change inside a day | `jobs/18_fgs_changes.ipynb:231` | Low, proved |
| W14 | `pop_pct` is described as a rank among populated cells. It ranks all cells, empty ones too, so scores sit higher than described | `utils/grid100.py:286`, `utils/grid_build.py:153` | Low, proved |

## 2. Things that can fail

| ID | What happens, and to whom | Where | Trigger | Fix | Severity | Size |
|---|---|---|---|---|---|---|
| F1 | Warnings are fourth in line. The steps before them have limits adding up to 43 minutes. The whole chain adds up to 83, and a long run makes the next one skip | `master/Master_polling.ipynb:212` to `:457` | A slow forecast API during a flood | Run 11 and 13 first | Medium, proved from the limits. A normal run takes about 5 minutes, so this bites when a feed is slow or the run is repeated | S. Changes order only |
| F2 | One call, no second try. An empty or short reply closes every missing warning, in the app and in the log | `jobs/11_flood_warnings_ingest.ipynb:382` | A partial reply | Try again. If many vanish at once, ask twice before believing it | High if it occurs. Suspected | S. Changes behaviour |
| F3 | A failure of the MP or storm step ends the weekly run. New warning areas are then in place without their lookup, so warnings there drop out of the constituency tables | `master/Master_weekly.ipynb:130`, `:188` | The Parliament API is down on a Sunday, or the storm page changes | Run every step. Fail at the end, as polling does | Medium, proved | S |
| F4 | A failed forum or authority load is printed, and the run says success | `master/Master_weekly.ipynb:206`, `:230` | ONS renames a service, which has happened | Report it at the end | Medium, proved | S |
| F5 | The flood band clip has two hours. A full build once took 7 hours 43 minutes. Any change in the areas starts it again from nothing | `master/Master_weekly.ipynb:251`, job 39 | The EA changes one boundary. If it changes one most weeks, the clip never finishes | Clip only areas that changed | Medium, suspected. The old run may have used fewer workers | M |
| F6 | A new flood map does nothing: finished tiles are skipped by default | `jobs/30_build_hazard_rasters.ipynb:89` | Pointing job 30 at a new snapshot | Keep each snapshot's files apart | Medium, proved | S |
| F7 | Rows are deleted, then added, in two steps. A reader in between sees no forecast or no guidance. A crash there leaves a hole until the next run. The grid is worse: a part-built table for its whole run | `utils/helpers.py:903`, `jobs/36_ingest_rfg.ipynb:207`, `jobs/37_rfg_exposure.ipynb:215`, `jobs/34_build_exposure_grid.ipynb:217` | Opening the page at that moment | One replace in a single step | Medium, proved | M |
| F8 | Job 07 downloads a package on every poll, with no version set. If the package site is down, or a new version breaks something, the forecast stops | `jobs/07_compute_intersections.ipynb:9`, and six more | A bad release | Set versions, or use the job's environment | Medium, proved | S |
| F9 | Re-running job 32 with its file boxes blank removes fire and combined authorities. The file paths are written down nowhere | Job 32 | Someone re-runs it in a year | Record the paths. Refuse blank when rows exist | Medium, proved | S |
| F10 | The workflow file is out of date and would start at once if deployed, beside the masters | `workflows/databricks_workflows.yml:66` | Someone deploys the bundle | Pause it now, retire it later | Medium, proved | S |
| F11 | Job 36 cannot tell that an update is already stored, so it rewrites it on every poll and wakes job 37 | `utils/rfg.py:101` | Always, if Spark returns times with no zone, as it does locally | Compare in one zone | Medium, proved locally | S. Same figures |
| F12 | Job 39 leaves a row marked "running" for ever on each week it has nothing to do | `jobs/39_clip_nafra_to_areas.ipynb:134` | Every quiet week | Close the row before leaving | Low, proved | S |
| F13 | Health does not look at the archive's age or gaps, the age of areas, lookup, storms or thresholds, or at forums and authorities | Job 22 | Any of them stops | Add checks that warn | Medium, proved | S |
| F14 | A tile that failed in job 33 can be marked as done, because centre points are added to it | `jobs/33_build_address_points.ipynb:263` | A tile fails on the first build | Count only real addresses as done | Medium, proved | S |
| F15 | A forecast re-issued after 23:00 UTC waits until 09:00 | `config.py:205` | An overnight upgrade | Ask all night. The call is cheap | Closed. The owner says the statement is not re-issued overnight | None |
| F16 | Areas change weekly, people counts by hand. New areas have none | Job 03, `Master_exposure` | Any new area | Run 35 when areas change | Medium, proved | M |
| F17 | The weekly and quarterly runs can both run job 06 at once | Both masters | The first of a quarter is a Sunday | Move the quarterly run | Low, proved | S |
| F18 | The Schedule button runs the working copy, not `main` | [SCHEDULING.md](SCHEDULING.md) | Someone switches branch in the workspace | Jobs that read `main` | Medium. From Databricks' documentation, extract only | M |
| F19 | The NHS interface job 31 uses is due to retire in September 2027 | `utils/critical_sites.py` | The date | Move to the new service, or Premium | Low now | M |

## 3. Security and data protection

Reported separately to the owner.

## 4. Structure

| ID | What | Fix |
|---|---|---|
| S1 | The same lines that find the project folder open 49 of 54 notebooks. Install and reload blocks repeat in the exposure jobs | One small helper |
| S2 | Three copies of "share of each area in each boundary": 06, 41, 42 | One function |
| S3 | The MP lookup is written out in 13, 14 and 19 | One function |
| S4 | The readings file is parsed in both 08 and 10 | One function |
| S5 | Schedules are described in four places that disagree: masters, workflow file, guide, handover | One place. See [SCHEDULING.md](SCHEDULING.md) |
| S6 | Functions nothing calls: `build_geojson_polygon`, `reference_table`, `load_tile_checkpoint`. Several in `grid100.py` serve only their tests | List, then remove with your agreement |
| S7 | Three working tables of job 31 have no name in `config.py` | Name them |

### Where documents and code disagree

The code is what happens. These lines are wrong.

| Document | Says | The code |
|---|---|---|
| `workflows/scheduling_guide.md` | Four masters, jobs 01 to 12 | Five masters, 44 jobs |
| `workflows/databricks_workflows.yml` | Ending with `no_file` fails the run | A notebook that ends early with a message is a success to a Databricks task |
| `README.md`, `scheduling_guide.md` | Re-run job 10 later for a late file | After midnight UTC it asks for a different day |
| `docs/HANDOVER.md` | Weekly is boundaries, MPs and lookup | Also 39, 40, 41 and 42 |
| `docs/EXPOSURE_AND_RISK_GRID_PLAN.md` | Jobs 30, 31 and 33 to 35 are built, not run | Pull requests 87 and 134 give results from runs |
| `config.py:401` | Job 31 is not yet built | It is |
| Header of job 32 | A skeleton | It is complete |
| Header of job 39 | Run by hand | Weekly too |
| Table comment, job 09 | `is_active = false` marks missing measures | Always true (`jobs/09_ea_rt_measure_register.ipynb:708`) |
| `UPCOMING.md` | Premium "switches with one widget" | The widget stops the job |
| `README.md` data model | Every table the pipeline builds | See below |

**`docs/data_model.py`: retire it.** It leaves out storms, rain reference, data sources, job runs, forums, authorities and flood bands by area, and draws two views as tables. It needs a separate program, and two large images must be made again by hand. The diagrams in [DATA_FLOWS.md](DATA_FLOWS.md) cover the same ground, and a test fails when a job is missing from them. I have not deleted it.

## 5. Speed and cost

I have no run times or bills, so these are places to look, not findings.

- Polling starts about 12 notebooks, 96 times a day. Each start costs time. Whether that matters: not known.
- F11 makes job 36 rewrite, and job 37 start, on every poll while guidance exists.
- Jobs 13, 14, 18, 19 and 20 rebuild even when neither the forecast nor the warnings changed. On a quiet day that is nearly every run. The health check uses their age, so a skip would need to record that it looked.
- Job 25 replays the whole history once an hour. Fine today. It grows.

## What is good. Leave it alone

- Shapes first, statement last. A half-finished ingest mends itself.
- The log of completed overlaps, which keeps half-done forecasts from every reader.
- Checks that refuse a small download, in 03 to 06, 41 and 42.
- History kept as issued, never rewritten.
- The add-only warnings log.
- Hard logic in plain functions in `utils/`, tested without Databricks.
- The archive winning over the live tail by day and by reading.
- Polling steps that fail alone.
- One wording function shared by live and past briefings.
- An app that checks the age of the health table, so a dead pipeline shows.
- Code that says what it does not know. Rare, and worth keeping.

## Target structure

Not a rewrite. The same tables, the same notebook names.

```mermaid
flowchart LR
    IN[/"Outside sources"/]:::src
    A["Feeds<br/>01 11 23 36 side by side"]:::job
    B["Overlay and join<br/>07 13 14 18 37"]:::job
    C["Products and checks<br/>19 20 25 22"]:::job
    D["Weekly references<br/>03 04 05 40, then one<br/>boundary step for 06 41 42"]:::job
    E["Exposure<br/>29 to 35 and 39,<br/>rebuilt by tile when inputs change"]:::job
    T[("Same tables, same names")]:::open
    APP{{"Flood Planning App"}}:::app
    IN --> A --> B --> C --> T --> APP
    IN --> D --> T
    IN --> E --> T
    D --> E
    E --> B
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Four changes make up nearly all of it.

1. Feeds run side by side, so warnings wait for nothing.
2. One function does every boundary share.
3. Exposure knows what it was built from, and rebuilds what changed.
4. One place says what is scheduled.

**Risks.** Moving a schedule can run a job twice: [SCHEDULING.md](SCHEDULING.md) gives an order that avoids it. Rebuilding exposure moves published figures: warn readers first. Shared functions can move a figure without anyone noticing: pin today's results in tests before touching them.

## Proposed changes

`main` is untouched. **Done** means done on the branch named and not yet run on Databricks. [CHECK_ON_DATABRICKS.md](CHECK_ON_DATABRICKS.md) says what to run.

- `claude/notebooks-review` holds the documents and the changes that move no figure.
- `claude/notebooks-review-fixes` holds the same, and the fixes that do change behaviour.

### Safe, same behaviour

| No. | Change | Finding | Size | Where it stands |
|---|---|---|---|---|
| 1 | Pin today's results in tests: 06, 41, 42, 13, 14, 19, 08, 10 | S1 to S4 | M | Part done: the code shared by 06, 41, 42, 13, 14 and 19 |
| 2 | One boundary share function | S2 | S | Done, `claude/notebooks-review` |
| 3 | One MP lookup | S3 | S | Done, `claude/notebooks-review` |
| 4 | One readings file parser | S4 | S | Not done |
| 5 | Close the `job_runs` row when job 39 skips | F12 | S | Done, `claude/notebooks-review` |
| 6 | Recognise a stored rapid flood guidance update. Do this with or after 13, because today's rewrite hides part of W2 | F11 | S | Done with 13, `claude/notebooks-review-fixes` |
| 7 | Name job 31's working tables in `config.py` | S7 | S | Done, `claude/notebooks-review` |
| 8 | Set package versions to those in use. I need the versions from you | F8 | S | Waits for you |
| 9 | Correct the wrong comments and guide lines listed above | S5 | S | Done, `claude/notebooks-review` |
| 10 | Mark the workflow file as paused and out of date | F10 | S | Waits for you |

### Changes behaviour

| No. | Change | Finding | Size | Where it stands |
|---|---|---|---|---|
| 11 | Warnings first in polling | F1 | S | Waits for you |
| 12 | Load every missing archive day. Delete only what is held | W6 | S | Done, `claude/notebooks-review-fixes` |
| 13 | Count rapid flood guidance again when it changes | W2 | S | Done, `claude/notebooks-review-fixes` |
| 14 | Linked coastal areas on every day | W8 | S | Done, `claude/notebooks-review-fixes` |
| 15 | Convert mAOD thresholds before trusting a bare "m" | W3 | S | Not wanted. The owner leaves it as it is |
| 16 | Second try, and a check on sudden mass closure of warnings | F2 | S | Second try done, `claude/notebooks-review-fixes`. The check on mass closure waits for you |
| 17 | Log a warning that returns, and join its spells | W5 | M | Done, `claude/notebooks-review-fixes` |
| 18 | Fall back to the saved copy of a failed site source | W4 | S | Done, `claude/notebooks-review-fixes` |
| 19 | Weekly steps run alone and fail at the end | F3, F4 | S | Waits for you |
| 20 | Rebuild exposure tiles when their inputs change | W1, F6, F14 | M | Waits for you |
| 21 | Stop, rather than store zero, where a flood map was not loaded | W7 | S | Done, `claude/notebooks-review-fixes` |
| 22 | Leave out past days from the situation | W9 | S | Waits for you |
| 23 | Replace rows in one step | F7 | M | Waits for you |
| 24 | More health checks | F13 | S | Waits for you |
| 25 | Ask for the forecast through the night | F15 | S | Not needed. No overnight re-issue |
| 26 | Judge timing for each gauge and area | W11 | S | Waits for you |
| 27 | Move weekly, then polling, to Jobs | F18 | M | Waits for you |
| 28 | Test each forecast polygon against the warnings that followed. New job 49, new table | D60 | M | Done, `claude/notebooks-review`. Changes no existing figure |
| 29 | Compare an amended statement with its own first version | W13 | S | Done, `claude/notebooks-review-fixes` |
| 30 | Draft briefings from Low risk upwards: `BRIEFING_MIN_RISK_RANK` from 1 to 2 | D59 | S | Done, `claude/notebooks-review-fixes` |

Of the rest I would take 24 first: a health check on the age of the thresholds file and on missing days in the archive.

## What the owner has answered

- The live schedule is the Schedule button. A normal polling run takes about 5 minutes, seen in Databricks on 24 December 2026. When a step fails, the whole run is done again and takes about 11: 3 of the 24 runs shown that morning. The two opened were both job 11 timing out after 30 seconds on its one try (F2).
- HadUK-Grid is a governed dataset on the platform. The fire and combined authority files are in a volume.
- The mapping, import list and thresholds files belong to the owner's department and change quarterly. The thresholds file in use is dated 1 February 2026, so newer ones may not be loaded.
- The project may use the National Receptor Dataset if it can get a copy. Its licence terms still need reading.
- No supported Met Office forecast feed is available to this pipeline.
- The rest are decisions D55 to D60 in [DECISIONS.md](DECISIONS.md).

## Questions still open

1. What do the queries under W2, W3, W6 and W7 return?
2. Is polling limited to one run at a time? It does run `Master_polling`, from the workspace folder.
3. Can you make a job with several tasks?
4. What are the paths of the HadUK-Grid data and the fire and combined authority files?
5. The questions at the end of [DECISIONS.md](DECISIONS.md).

## What left the README

These sections repeated what the new documents say. The old text is in Git at `c2c2fec`.

| Section removed | Now in |
|---|---|
| Data model picture and how to rebuild it | [DATA_FLOWS.md](DATA_FLOWS.md). The picture files are still there |
| Scheduling text | [SCHEDULING.md](SCHEDULING.md) |
| Table inventory | [TABLE_CATALOGUE.md](TABLE_CATALOGUE.md) |
| Polling, daily, weekly and quarterly diagrams | [SCHEDULING.md](SCHEDULING.md) |
| "How the tables are built" diagram and most of its text | [DATA_FLOWS.md](DATA_FLOWS.md) |
| File tree | [DATA_FLOWS.md](DATA_FLOWS.md), and one paragraph in the README |

Three details were only in the old table list, so they are kept here. `fgs_risk_polygons` holds coastal shapes as lines, and `intersection_pct` is blank for a line in `fgs_ea_area_intersections`. `fgs_aoc_polygons` links to `fgs_risk_blocks` by `risk_area_block_id`. `fgs_changes_log` also counts how many constituencies each statement flags, in its `flagged_` and `medium_plus_` columns.

## Where this stopped

The documents are complete. The changes marked done above are on the two branches. Each was tested here, and none has run on Databricks. A new session can start from the rest of the list.

The fixes branch was then read line by line. Three gaps were closed: guidance that a newer update replaced kept its valid mark (W2), a tile with no flood map from any source was passed over in silence (W7), and job 10 compared the live readings with 28 days of archive where a few will do. Two rare cases in the warning log stay as they are on `main`: a warning whose level rises while it is out of the feed, and a poll that fails at the moment a warning drops out.

**Not done.** Most publishers' pages could not be opened: [DATA_IMPORTS.md](DATA_IMPORTS.md) lists the sites. I read the test files for what they cover and ran them all, but did not check each assertion by eye. Jobs 45 to 48 and their helpers were read line by line on 24 December 2026, before they joined `main`.

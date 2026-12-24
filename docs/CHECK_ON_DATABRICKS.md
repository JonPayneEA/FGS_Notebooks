# Checking the changes on Databricks

**Parts 1 and 2 were done on 24 December 2026, before the merge, except jobs 31 and 33.** Do those before you next need them. This is what to run, in what order, and what you should see.

**Before you start.** The schedules run the working copy in the workspace folder. If you switch that folder to a branch, the next poll runs the branch. So use a **second Git folder** for these checks and leave the scheduled one on `main`. The tables are shared: a job run from the second folder writes to the live tables, as it would on `main`.

**To undo.** Go back to `main`. To put a table back as it was, use `RESTORE TABLE <name> TO VERSION AS OF <n>`, with the number from `DESCRIBE HISTORY <name>`. Note the number before you run.

## Part 1. Shared code: no figure should move

| Step | Run | Expect |
|---|---|---|
| 1 | `06_compute_lookup` | "success", and no row from the query below |
| 2 | `41_load_lrf_boundaries`, then `42_load_ctyua_boundaries` | "success", and the same check on `ea_area_lrf_lookup` and `ea_area_ctyua_lookup` |
| 3 | `13`, `14`, then `19` | "success", and the same number of rows as before |
| 4 | `39_clip_nafra_to_areas`, with **`skip_if_unchanged` set to yes** first. Left at "no" it rebuilds everything, which once took nearly 8 hours | It stops early, and its newest row in `job_runs` says succeeded, not running |
| 5 | `49_fgs_polygon_outcomes` with `write_table` set to no | It prints its results and ends "trial" |
| 6 | `49_fgs_polygon_outcomes` with `write_table` set to yes | "success", and a new table `fgs_polygon_outcomes`. No other table changes |

For steps 5 and 6, run job 25 first. Read the river figures: the share with a warning should rise from Low to High. The first run may take some minutes, because it reads every stored statement.

For step 1, put the version from before the run in place of `<n>`:

```sql
SELECT ea_area_code, constituency_id, round(intersection_pct, 9) AS share FROM prd_dash_lab.flood_forecasting_unrestricted.ea_area_constituency_lookup
EXCEPT
SELECT ea_area_code, constituency_id, round(intersection_pct, 9) FROM prd_dash_lab.flood_forecasting_unrestricted.ea_area_constituency_lookup VERSION AS OF <n>;
```

## Part 2. The fixes: figures move only where they were wrong

This branch contains Part 1. Do Part 1 first.

**One thing is urgent.** The EA keeps archive files for about 28 days. Run step 1 soon: every day you wait, the oldest missing day may go for good.

| Step | Run | Expect | What it changes |
|---|---|---|---|
| 1 | The query under W6 in [REVIEW.md](REVIEW.md), then `10_ea_rt_daily_archive`, then the query again | It prints the missing days and loads up to 5. Run it again until none are left that the EA still has. The live table loses only days the archive holds | `ea_rt_readings_bronze`, `ea_rt_readings_live` |
| 2 | `36_ingest_rfg`, twice | The second run exits "no_change". On `main` it stores the update again every time | `rfg_updates`, `rfg_polygons` |
| 2b | `36_ingest_rfg` once with `backfill` set to yes | It clears "still valid" marks left on old guidance, for the 50 most recent updates. After this, each poll checks updates from the last 7 days by itself | `rfg_updates`, `rfg_polygons` |
| 3 | `37_rfg_exposure`, twice | The first may count many old updates again, once, and may take a while. The second exits "no_change". The query under W2 then returns nothing | `rfg_polygon_*` |
| 4 | `11_flood_warnings_ingest`, twice | The second says no change, or logs only real changes. If the service is slow it now asks up to four times before it fails | `flood_warnings_*` |
| 5 | `25_warning_history_periods` | It prints how many warnings left the feed and came back. Zero is likely: old returns were never logged | `ea_warning_*` |
| 6 | `31_build_critical_sites`, with `use_osm` = no | "success", with the same counts by group as before. If it stops, read the message: it names the group that fell, or the flood tiles that are missing | `critical_sites` |
| 7 | `33_build_address_points`, with `tiles` set to one tile already in the table | It gets past the raster check. **It rewrites that tile**, with the same figures | `exposure_address_points` |
| 8 | `20_mp_briefing_drafts` | Fewer drafts for the current statement. None whose worst risk is Very Low, unless a warning is in force there | `mp_briefing_drafts` |
| 9 | `18_fgs_changes`, twice | The first says it kept this version of the statement. The second does not. Differences appear in `fgs_amendment_changes` only after the next real amendment | Two new tables. `fgs_constituency_changes` is unaffected |

**Coastal areas (W8)** need no run. The next statement with a coastal risk lasting several days should show the linked warning areas on each day.

### What could surprise you

- **Jobs 31 and 33 may name tiles with no flood map at all.** They carry on and store no flood risk there. That is right only beyond the edge of the flood maps, such as small islands. Read the list.
- **Very Low drafts for the current statement disappear.** Job 20 replaces drafts nobody has reviewed. Reviewed ones and older statements stay.
- **Steps 6 and 7 may stop where `main` carried on.** That is the point: a flood source was missing and would have been stored as zero. If a tile truly has no data for a source, set `allow_missing_rasters` to yes.
- **`Master_exposure` does not pass the new setting to job 33.** If 33 stops there, run it by hand with the setting, then start the master again from step 34.
- **Step 6 may also stop because the count of sites fell by more than a tenth.** If the fall is real, set `allow_fall` to yes.
- **Master_daily can take longer** on a night with several days to catch up. Five days is the most it will load, inside a limit of two hours.
- **Old mistakes stay.** Stored coastal statements and missed returns are as they were. Your decision is to leave forecasts as issued and rebuild the tables worked out from them (D56 in [DECISIONS.md](DECISIONS.md)).

## Part 3. Jobs 45 to 48, the proof of concept

They write only their own tables, and one row in `data_sources`. They ran as expected on 24 December 2026. This is the order if you need to start again.

| Step | Run | Expect |
|---|---|---|
| 1 | `15_rt_station_measure_register`, if it has never been run | It fills the station tables that 45 and 46 read |
| 2 | `46_build_catchments`, with `trial` set to yes, then no | About 5 minutes. Most outlines with a published area agree with it. "trial", then "success" |
| 3 | `45_radar_intense_rain` | "success". On a dry day there may be no clusters |
| 4 | `47_catchment_rain_forecast` | "success". The first run reads the last 36 hours of forecasts |
| 5 | `48_catchment_rain_observed` | "success". It works out the last 48 hours |

This says how often the live table holds all four readings of an hour, which job 48 needs:

```sql
SELECT quarters, count(*) AS gauge_hours FROM (
  SELECT l.measure_uri, date_trunc('HOUR', l.date_time - INTERVAL 1 SECOND) AS h, count(DISTINCT l.date_time) AS quarters
  FROM prd_dash_lab.flood_forecasting_unrestricted.ea_rt_readings_live l
  JOIN prd_dash_lab.flood_forecasting_unrestricted.ea_rt_measure_register r USING (measure_uri)
  WHERE lower(r.parameter) = 'rainfall' AND try_cast(r.period AS DOUBLE) = 900
    AND l.date_time < date_trunc('HOUR', current_timestamp()) - INTERVAL 2 HOURS
  GROUP BY 1, 2)
GROUP BY quarters ORDER BY quarters;
```

Most should be 4. If many are lower, job 48 leans on the radar for recent hours, and rain totals in the app run low until the archive arrives.

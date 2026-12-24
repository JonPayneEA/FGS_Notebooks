# Checking the review branches on Databricks

The tests pass, but nothing on these branches has run on Databricks. This is what to run, in what order, and what you should see.

**Before you start.** The schedules run the working copy in the workspace folder. If you switch that folder to a branch, the next poll runs the branch. So use a **second Git folder** for these checks and leave the scheduled one on `main`. The tables are shared: a job run from the second folder writes to the live tables, as it would on `main`.

**To undo.** Go back to `main`. To put a table back as it was, use `RESTORE TABLE <name> TO VERSION AS OF <n>`, with the number from `DESCRIBE HISTORY <name>`. Note the number before you run.

## Part 1. `claude/notebooks-review`: no figure should move

| Step | Run | Expect |
|---|---|---|
| 1 | `06_compute_lookup` | "success", and no row from the query below |
| 2 | `41_load_lrf_boundaries`, then `42_load_ctyua_boundaries` | "success", and the same check on `ea_area_lrf_lookup` and `ea_area_ctyua_lookup` |
| 3 | `13`, `14`, then `19` | "success", and the same number of rows as before |
| 4 | `39_clip_nafra_to_areas`, when the areas have not changed | It stops early, and its newest row in `job_runs` says succeeded, not running |
| 5 | `49_fgs_polygon_outcomes` with `write_table` set to no | It prints its results and ends "trial" |
| 6 | `49_fgs_polygon_outcomes` with `write_table` set to yes | "success", and a new table `fgs_polygon_outcomes`. No other table changes |

For steps 5 and 6, run job 25 first. Read the river figures: the share with a warning should rise from Low to High. The first run may take some minutes, because it reads every stored statement.

For step 1, put the version from before the run in place of `<n>`:

```sql
SELECT ea_area_code, constituency_id, round(intersection_pct, 9) AS share FROM prd_dash_lab.flood_forecasting_unrestricted.ea_area_constituency_lookup
EXCEPT
SELECT ea_area_code, constituency_id, round(intersection_pct, 9) FROM prd_dash_lab.flood_forecasting_unrestricted.ea_area_constituency_lookup VERSION AS OF <n>;
```

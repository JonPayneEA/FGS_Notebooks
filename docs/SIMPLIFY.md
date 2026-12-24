# What could be simpler

Ranked by how much goes away for the effort and the risk. Rank 1 and the MP lookup in rank 3 are done on `claude/notebooks-review`. The rest is a proposal.

| Rank | Change | Goes away | Effort | Figures change | Verdict |
|---|---|---|---|---|---|
| 1 | One function for "share of each area in each boundary" | Two of three copies, in 06, 41, 42 | S | No | Now |
| 2 | Stop shipping a second schedule definition | A 314-line file that is wrong | S | No | Now |
| 3 | Shared setup, MP lookup and archive reader | A block repeated in 49 of the 54 notebooks, a query repeated in 3, a parser repeated in 2 | S to M | No | Now, a few notebooks at a time |
| 4 | AddressBase Premium for sites and homes | Three site sources, job 31's joins, the 2027 NHS deadline | M | Yes, a lot | Later, when access is granted |
| 5 | Retire tables nobody reads | Up to 6 tables and 1 job | S | No | Ask first, then later |
| 6 | Use what the platform already holds | Some downloads | S to look | Perhaps | Look now |
| 7 | OS NGD address and buildings | As 4, by another route | M to L | Yes | Not now |
| 8 | National Receptor Dataset | Perhaps 31, 33 and 34 | M | Yes, a lot | Ask one question now |

## 1. One area-in-boundary function

**Replaces.** `utils/lrf.py` and `utils/ctyua.py` are 42 lines each and differ in little but the names. Job 06 has the same calculation again, against constituencies. Jobs 41 and 42 are 137 and 134 lines that do the same thing to two boundaries.

**Better.** A fourth boundary, such as fire authorities, becomes a line in a table. A fix lands once.

**Worse.** Nothing, once the tests pin today's results.

**Figures.** None moved: the old and new code gave the same rows from the same made-up input.

**Verdict.** Done for the calculation, in `shares_in_boundaries()`. `utils/lrf.py` and `utils/ctyua.py` are still two files.

## 2. One schedule definition

**Replaces.** `workflows/databricks_workflows.yml` (314 lines) and the parts of `scheduling_guide.md` that contradict the masters.

**Better.** Nobody can deploy a second set of schedules by mistake.

**Worse.** If the bundle is in use after all, this would be the wrong one to retire. That is why it is a question first.

**Verdict.** Now, once you confirm which is live. See [SCHEDULING.md](SCHEDULING.md).

## 3. Shared code for repeated steps

| Repeated | Where | Shared version |
|---|---|---|
| Finding the project folder and adding it to the path, about 8 lines | 49 of the 54 notebooks | Cannot go entirely, because a notebook must find the folder before it can import. It can shrink to 3 lines |
| "Install if missing" and "reload config" blocks | 29 to 37, 39, and the pilot | One helper, or the environment set on the job |
| `%pip install -q geopandas` with no version | 03, 05, 06, 07, 12, 41, 42 | One pinned `requirements.txt`, or the job's environment |
| One MP per constituency, as SQL | 13, 14, 19 | Done: `mp_by_constituency_sql()` |
| Download and parse of a readings file | 08, 10 | One function. Job 10 already loads any missing day on this branch, but still parses the file itself |
| Replace rows for one key: delete, then append | `replace_statement_rows`, 36, 37 | One function that does it in a single step, which also fixes F7 |

**Figures.** None should move. **Verdict.** Now, in small commits, each with the tests that pin today's behaviour first.

## 4. AddressBase Premium

Ordnance Survey's address product. Each address has a classification, such as a house, a school or a pumping station.

**How much of the switch is written?** None. `critical_source` in job 31 is a drop-down (`jobs/31_build_critical_sites.ipynb:102`) and a line that stops the job with "not built" (line 115). `UPCOMING.md` says "the pipeline switches with one widget and no downstream change". The code does not support that. Job 33 has no filter for homes either.

**What could go.**

| Job | Lines | With Premium |
|---|---|---|
| 31 critical sites | 327, plus 309 in `utils/` | Fetching from schools, NHS and OpenStreetMap, and most of the matching of duplicates. Perhaps two thirds |
| 32 responder areas | 280 | Stays. It is about boundaries |
| 33 address points | 279 | Stays, but reads Premium in place of the ONS list, and can keep homes only |
| 34 grid | 231 | Stays |
| 35 area exposure | 367 | Stays |

So Premium simplifies one job of five. Its real gain is accuracy: people spread over homes, not over every address. That is the largest known error in the exposure figures.

**What Premium would not give.** People, age, health or deprivation. Flood bands. How many pupils or beds. Whether a home is occupied. Reliable building footprints. It says a thing is a care home, not whether it is open for business.

**The end date.** OS says AddressBase, AddressBase Plus and Plus Islands stop on **29 November 2027**. Premium is not on that list. [OS end-of-life notices](https://docs.os.uk/os-downloads/resources/product-resources/end-of-life-product-notices), search extract, not opened. One reseller's page gives Premium the same date. OS is the better witness, but ask your OS account contact before building on it. OS steers new work to its National Geographic Database (NGD).

**What it needs.** The Access Approver's agreement and the restricted data request named in `UPCOMING.md`. A list of classification codes for each site group. A home or not-home rule.

**What would change.** Every people, homes and sites figure. Town centres fall, housing estates rise. Tell readers of the app before it happens.

**Side by side.** Write to new tables with a suffix. Compare totals for England (about 56.5 million people should not move), then the 50 areas that change most. Switch the app only after someone has looked at those 50.

**Verdict.** Later, once access is granted. Until then, take the Care Quality Commission list for care homes.

## 5. Tables with no reader

No job on `main` and no page of the app reads these. A person may.

| Table | Written by | Evidence | If retired |
|---|---|---|---|
| `ea_administrative_areas` | 12 | No other mention in `jobs/`, `utils/`, `explore/` or the app | Job 12 goes too |
| `ea_rt_wiski_lookup` | 16 | A view kept for an old name | One statement goes |
| `geography_flood_exposure` | 32 | Restricted. No reader | Half of job 32 goes |
| `ea_area_constituency_exposure` | 35 | Restricted. No reader | One write goes |
| `ea_fw_timing_validation` | 27 | Restricted. Probably read by hand | Keep. It answers a real question |
| `fgs_aoc_polygons`, `fgs_risk_blocks` | 01, 02 | Read only if one setting changes | Keep. Cheap, and part of the record |

`ea_rt_station_measures` has no reader on `main` but the pilot needs it. Keep it.

**To check use.** Open each table in Databricks Catalog Explorer and look at its lineage and recent queries. **Verdict.** Ask first.

Three pairs look like the same facts twice and are not. `ea_rt_readings_live` and the archive meet in a view. `ea_warning_episodes` and `ea_warning_periods` differ by level. `ea_rt_stations` and the register overlap, and could be one table some day.

## 6. What the platform already holds

The pipeline already reads three shared volumes: ONS, Defra and OpenStreetMap. There may be tables that replace a download. Run this in a Databricks SQL window. It reads names only.

```sql
SELECT table_catalog, table_schema, table_name, comment, last_altered
FROM   system.information_schema.tables
WHERE  table_catalog LIKE 'prd_dash%'
  AND  lower(concat_ws(' ', table_schema, table_name, comment)) RLIKE
       'address|uprn|ngd|receptor|building|care_home|cqc|school|gias|ods|constituenc|resilience|authority|lsoa|census|imd|rofrs|rofsw|nafra|recorded_flood|historic_flood|defence|aims|reservoir|warning_area|hydrology|rainfall|haduk|cosmos|soil|era5|radar|ukv|mogreps|lidar'
ORDER  BY table_catalog, table_schema, table_name;
```

Then the same for files:

```sql
SELECT volume_catalog, volume_schema, volume_name, comment
FROM   system.information_schema.volumes
WHERE  volume_catalog LIKE 'prd_dash%'
ORDER  BY volume_catalog, volume_schema, volume_name;
```

You see only what you have rights to, so an empty answer is not proof. The query has not been run. Send me the result and I will match it to the jobs.

## 7. OS NGD address and buildings

**Replaces.** The same as Premium. The Built Address feature type carries detailed classification, by [OS's own comparison](https://docs.os.uk/more-than-maps/using-addressing/which-address-product-should-i-use), search extract. The buildings data would give outlines.

**Better.** It is where OS is putting its effort, and it has no end date.

**Worse.** A new layout to learn, and OS says it does not map straight back to AddressBase. Whether the platform holds it: not known. Query 6 will say.

**Verdict.** Not now. If query 6 finds it, choose it over Premium and skip a migration.

## 8. National Receptor Dataset

The Environment Agency's own list of what a flood could harm: homes, buildings, services.

**What is known.** It is built on AddressBase Premium and **is not open data**. Registered users can download it, under a conditional licence. [EA support page](https://support.environment.data.gov.uk/hc/en-gb/articles/360003352697-How-can-I-get-a-copy-of-the-National-Receptors-Dataset-NRD-), search extract. The latest edition named there is 2023.

**Replaces.** It might stand in for sites and homes at once, in jobs 31 and 33, in terms the organisation already uses in its own appraisals.

**Worse.** An old picture by design. No people. Terms may limit what an app can show.

**Verdict.** One question now: can this project have a copy, and may it show area totals from it? If yes, it is the cheapest route to homes, and beats waiting for Premium.

## Leave alone

Some things look complicated and earn it. The order in which job 01 writes its tables. The log of completed overlaps. The row-count checks before a table is replaced. The archive and live split for readings. The telemetry matching rules, which took about 20 pull requests to get right and have tests to show for it.

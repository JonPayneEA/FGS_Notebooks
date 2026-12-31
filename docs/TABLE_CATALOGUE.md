# Table catalogue

One row per table. All live in the catalogue `prd_dash_lab`. **Open** means the schema `flood_forecasting_unrestricted`. **Restricted** means `flood_forecasting_restricted`, which holds anything built from address-level data.

How to read a row:

- **Written by** and **Read by** are job numbers. [DATA_FLOWS.md](DATA_FLOWS.md) says what each job does. A job that reads its own table back is not listed as a reader.
- **App** gives the main pages of the app's `main` branch that read the table, found by following the app's code from query to page. It is not every page. "none" means no page reads it. "Draft" means only the app's `claude/new-look` branch does.
- **Refresh**: "replaced" means the whole table is rewritten, so no history is kept in it. "Kept" means old rows stay. Databricks also keeps recent versions of any table for a limited time. How long is set in the workspace: not known here.
- **Status**: live (on a schedule), by hand, one-off, trial (jobs 45 to 48, a proof of concept), or no reader found. A table with no reader found may still be read by someone's own query, which this review cannot see.

Nobody should write to these tables by hand, except `economics_assumptions` and the review columns of `mp_briefing_drafts`.

## The forecast

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `fgs_statements` | One Flood Guidance Statement | 01, 02 | 07, 14, 18, 19, 20, 21, 22, 24, 26 | Previous forecasts, Event replay, Warnings vs FGS | Per statement, kept. An amendment replaces its own row | Open, live |
| `fgs_risk_polygons` | One risk shape, forecast day and flood source | 01, 02 | 07 | Overview, Previous forecasts | As above | Open, live |
| `fgs_aoc_polygons` | One area of concern map shape | 01, 02 | 07, only if `FGS_GEOMETRY_SOURCE` is `aoc` | none | As above | Open, live. No reader at the current setting |
| `fgs_risk_blocks` | One risk block, day and source, with no shape | 01, 02 | 07, only if `aoc` | none | As above | Open, live. No reader at the current setting |
| `fgs_ea_area_intersections` | One risk shape over one warning or alert area on one day | 07 | 20, 24, 26 | Overview, Target Area, Warnings vs FGS | Per statement, kept as first worked out | Open, live |
| `fgs_constituency_intersections` | One risk shape over one constituency on one day | 07 | 14, 18, 21, 24 | Overview, Constituency situation | As above | Open, live |
| `fgs_intersections_log` | One statement whose overlaps are complete | 07 | 14, 18, 19, 20, 21, 22, 24, 26 | none | As above | Open, live |
| `fgs_constituency_changes` | One difference from the statement before, by constituency, day and source | 18 | 19, 24 | Overview, Constituency situation | Per statement, kept | Open, live |
| `fgs_changes_log` | One comparison between two statements | 18 | 24 | Overview | Per statement, kept | Open, live |
| `fgs_statement_versions` | One constituency, day and source in one version of a statement, with its worst risk. Each version also has one row with no constituency, to say it was seen | 18 | 18 | none | Per version, kept | Open, live. Used only by 18 |
| `fgs_amendment_changes` | One difference between an amended statement and its own first version | 18 | none | none | Per statement, kept. A later amendment replaces it | Open, live. No page reads it yet |
| `fgs_constituency_exposure` | One constituency, calendar month and flood source, with days at each risk level | 21 | none | Exposure history | Nightly, replaced. Covers all stored statements | Open, live |
| `ea_warning_fgs_coverage` | One alert or warning, with the forecast that covered it | 26 | none | Warnings vs FGS | Nightly, replaced | Open, live |
| `fgs_polygon_outcomes` | One forecast shape, day and flood source, with the areas under it that had a warning | 49 | none | none | By hand, replaced. Covers all stored statements | Open, by hand |

## Warnings

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `flood_warnings_current` | One area with an alert or warning in the feed now | 11 | 13, 22, 25 | Constituency situation, Warning areas | Every 15 minutes, replaced | Open, live |
| `flood_warnings_log` | One change: new, level, message or closed | 11 | 25 | Draft | Added to, never changed. **Cannot be rebuilt** | Open, live |
| `ea_warning_messages_history` | One message from the older record | 25, once, from a file | 25 | Draft | One load | Open, one-off |
| `ea_warning_episodes` | One spell with any alert or warning in force in one area | 25 | 26, 27 | Warning history, Frequently warned, EA Area history | At most hourly, replaced from the two tables above | Open, live |
| `ea_warning_periods` | One spell at a single level inside an episode | 25 | 27 | none | As above | Open, live |

## Gauges and thresholds

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `ea_rt_readings_bronze` | One reading at one measure | 08, 10 | 09, 10, 23 (views) | Hydrometrics | Nightly, kept. **Cannot be rebuilt beyond about 30 days** | Open, live |
| `ea_rt_readings_live` | One recent reading at one measure | 23; days deleted by 10 | 10, 22, 23 (views) | none | Every 15 minutes. Four days at most | Open, live |
| `ea_rt_latest` | View: the newest live reading of each measure | 23 | none | River and Tidal Levels, Hydrometrics | Always current | Open, live |
| `ea_rt_readings_all` | View: archive and live readings as one series | 23 | 16, 27, and 48 (trial) | Hydrometrics, Rain gauges, Target Area | Always current | Open, live |
| `ea_rt_measure_register` | One measure, with its station and position | 09 | 10, 16, and 48 (trial) | Hydrometrics, River and Tidal Levels | When a new measure appears, added to | Open, live |
| `ea_rt_stations` | One station | 15 | 09, 16, and 45, 46 (trial) | none | Replaced by hand | Open, by hand |
| `ea_rt_station_measures` | One measure, from the stations API | 15 | 46 (trial) | none | Replaced by hand | Open, by hand. Read only by the trial |
| `ea_rt_telemetry_mapping` | One line of the mapping file, with the measure it matched | 16 | 28 | none | Replaced by hand | Open, by hand |
| `ea_rt_measures_mapped` | View: the register with gauge name and two other identifiers | 16 | 44 | Hydrometrics, Rain gauges | Follows its tables | Open, by hand |
| `ea_rt_wiski_lookup` | View: matched measures that have a WISKI number | 16 | none | none | Follows its table | Open. No reader found |
| `ea_thresholds_all` | One threshold from the thresholds file | 17 | 28 | none | Replaced by hand | Restricted, by hand |
| `ea_fw_threshold_gauge_links` | One flood warning threshold and the measure it belongs to | 28 | 27 | River and Tidal Levels, Hydrometrics, Gauge value | Replaced by hand | Restricted, by hand |
| `ea_fw_timing_validation` | One threshold crossing for one warning area, or one warning with none, and the lead time | 27 | none | none | Replaced by hand | Restricted, by hand. No reader found |

WISKI is the Environment Agency's hydrometric archive system. Its number identifies a gauge there.

## Boundaries

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `ea_flood_warning_areas` | One flood warning area with its shape | 03 | 06, 07, 22, 26, 35, 37, 39, 41, 42, 43, and 45 (trial) | Every map | Weekly, replaced | Open, live |
| `ea_flood_alert_areas` | One flood alert area with its shape | 03 | as above | Every map | Weekly, replaced | Open, live |
| `parliamentary_constituencies` | One UK constituency with its shape | 05 | 06, 07, 19, 22, 24, 35, 37, 43, and 45 (trial) | Overview, Constituency situation | Quarterly, replaced | Open, live |
| `ea_area_constituency_lookup` | One warning or alert area in one constituency, with the share | 06 | 13, 20, 24, 35 | Constituency situation, Target Area | Weekly, replaced | Open, live |
| `ea_administrative_areas` | One EA or Natural England administrative area | 12 | none | none | By hand, replaced | Open, one-off. No reader found |
| `lrf_boundaries` | One Local Resilience Forum with its shape | 41 | none | LRF Situation | Weekly, replaced | Open, live |
| `ea_area_lrf_lookup` | One warning or alert area in one forum, with the share | 41 | none | LRF Situation, LRF history | Weekly, replaced | Open, live |
| `ctyua_boundaries` | One county or unitary authority with its shape | 42 | none | Local authorities | Weekly, replaced | Open, live |
| `ea_area_ctyua_lookup` | One warning or alert area in one authority, with the share | 42 | none | Local authorities | Weekly, replaced | Open, live |
| `responder_geography_names` | One police, fire, health or council area name | 32 | 35 | none | By hand, replaced | Open, by hand |
| `oa_fire_authority` | One Census output area and its fire authority | 32 | 35 | none | By hand, replaced | Open, by hand |
| `district_responder_lookup` | One district and its combined and fire authority | 32 | 35 | none | By hand, replaced | Open, by hand |

## Exposure and risk

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `census2021_oa` | One Census output area in England: people, homes, ages, health | 29 | 33 | none | By hand, replaced | Open, by hand |
| `imd2025_lsoa` | One small area in England with its deprivation score | 29 | 33 | none | By hand, replaced | Open, by hand |
| `hazard_cells_100m` | One 100 m cell, flood source and band, with the share of the cell | 30 | 34, 43 | none | By hand, tile by tile | Open, by hand |
| `critical_sites` | One school, hospital, surgery, utility or other site | 31 | 32, 34, 35, 37 | none | By hand, replaced | Restricted, by hand |
| `exposure_address_points` | One England property number with its share of people and its flood band | 33 | 32, 34, 35, 37 | none | By hand, tile by tile. Finished tiles are never redone | Restricted, by hand |
| `exposure_grid_100m` | One 100 m cell with people, sites and a risk score | 34 | 22, 35 | Target Area | By hand, replaced | Restricted, by hand |
| `ea_area_exposure` | One warning or alert area: people, homes, sites and bands | 35 | 22 | Target Area, Warning areas, Overview | By hand, replaced | Restricted, by hand |
| `ea_area_overlaps` | Two areas of one kind that share addresses | 35 | none | Target Area, Warning areas | By hand, replaced | Restricted, by hand |
| `ea_area_constituency_exposure` | One area in one constituency, with people | 35 | none | none | By hand, replaced | Restricted. No reader found |
| `ea_area_coverage` | People covered by any warning or alert area, for England and by constituency | 35 | 22 | Coverage gaps | By hand, replaced | Restricted, by hand |
| `constituency_flood_exposure` | One England constituency: people by flood band | 35 | none | Constituency exposure, Coverage gaps | By hand, replaced | Restricted, by hand |
| `ea_area_geographies` | One area in one district, county, ward, police, fire or health area | 35 | 22 | Target Area, Target Area Summary | By hand, replaced | Restricted, by hand |
| `ea_area_sites` | One critical site in one warning or alert area | 35 | 22 | Sites at risk, Target Area | By hand, replaced | Restricted, by hand |
| `constituency_sites` | One critical site in one constituency | 35 | none | Constituency exposure | By hand, replaced | Restricted, by hand |
| `ea_area_exposure_tile_checkpoint` | One finished tile of job 35, packed | 35 | none | none | Working table | Restricted, by hand. Used only by 35 |
| `geography_flood_exposure` | One responder area: people by flood band | 32 | none | none | By hand, replaced | Restricted. No reader found |
| `ea_area_nafra_bands` | One area and flood band, with its shape | 39 | 43 | Target Area | Weekly, skipped if nothing changed | Open, live |
| `ea_area_nafra_tile_pieces` | One finished tile of job 39 | 39 | none | none | Working table, dropped after a good run | Open. Used only by 39 |

Job 31 also keeps three working tables, `critical_sites_raw_gias`, `critical_sites_raw_ods` and `critical_sites_raw_osm`, in the restricted schema. They hold what each source last returned. They have no name in `config.py`.

## Rapid flood guidance

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `rfg_updates` | One update, including "no guidance" replies | 36 | 22, 37 | Rapid Flood Guidance | When there is one, kept | Open, live |
| `rfg_polygons` | One polygon in one update | 36 | 37 | Rapid Flood Guidance, Overview | Kept. A revised update replaces its own rows | Open, live |
| `rfg_checks` | One row only: when the feed was last looked at | 36 | 22 | Rapid Flood Guidance | Every 15 minutes, replaced | Open, live |
| `rfg_polygon_exposure` | One polygon: people, homes and bands under it | 37 | 22 | Rapid Flood Guidance, Overview | Counted once per update, kept | Restricted, live |
| `rfg_polygon_constituencies` | One polygon in one constituency | 37 | none | Rapid Flood Guidance | As above | Restricted, live |
| `rfg_polygon_areas` | One polygon over one warning or alert area | 37 | none | Rapid Flood Guidance, Target Area | As above | Restricted, live |
| `rfg_polygon_sites` | One critical site under one polygon | 37 | none | Rapid Flood Guidance | As above | Restricted, live |

## Rainfall and radar

The last eleven tables belong to the proof of concept: experimental, and not for use in an incident. All are open.

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `ea_rain_haduk_daily` | One rain gauge and day of gridded rainfall | 44 | 44 | none | By hand, replaced | Open, by hand |
| `ea_rain_reference` | One rain gauge, period and day: normal, wet and dry lines | 44 | none | Rain gauges | By hand, replaced | Open, by hand |
| `radar_pictures` | One 15-minute radar picture | 45 | 45 | Draft | Deleted after a set number of hours | Open, trial |
| `radar_clusters` | One cluster of intense rain in one picture | 45 | 45 | Draft | Kept | Open, trial |
| `radar_cluster_areas` | One warning or alert area under one cluster | 45 | none | Draft | Kept | Open, trial |
| `radar_grid_cells` | One 1 km cell touched by one area | 45 | 45 | none | Rebuilt when the boundaries change | Open, trial |
| `gauge_catchments` | One river gauge and the land that drains to it | 46 | 47, 48 | Draft | By hand, replaced | Open, trial |
| `gauge_catchment_cells` | One catchment in one rain grid cell, with the share. Cumbria only | 46 | 47, 48 | none | By hand, replaced | Open, trial |
| `river_diagrams` | One gauge on one river diagram, and where it is drawn | 46 | none | Draft | By hand, replaced | Open, trial |
| `catchment_rain_forecast` | One forecast run, period and catchment | 47 | none | Draft | Kept | Open, trial |
| `catchment_rain_forecast_runs` | One complete forecast run | 47 | 47 | Draft | Kept | Open, trial |
| `rain_map_forecast` | One forecast run and step, as a packed map | 47 | none | Draft | Kept | Open, trial |
| `catchment_rain_observed` | One catchment and hour of rain that fell | 48 | 48 | Draft | Kept. Recent hours are worked out again | Open, trial |
| `rain_map_observed` | One hour of rain that fell, as a packed map | 48 | none | Draft | Kept | Open, trial |

## Products

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `mp_contact_details` | One sitting MP with public contact details | 04 | 13, 14, 19, 22, 24, 43 | Constituency situation, Exports | Weekly, replaced | Open, live |
| `fgs_constituency_mp_contacts` | One forecast shape, day, source and constituency, with the MP | 14 | 19, 20 | none | Every 15 minutes, replaced | Open, live |
| `flood_warning_constituency_contacts` | One warning in force in one constituency, with the MP | 13 | 19, 22 | none | Every 15 minutes, replaced | Open, live |
| `constituency_flood_situation` | One constituency: worst risk, warnings in force, MP | 19 | 20, 22 | Constituency situation | Every 15 minutes, replaced | Open, live. Also read by the Lakeview dashboard |
| `mp_briefing_drafts` | One draft briefing for one constituency and statement | 20, 24; `status` and `reviewed_by` by hand | none | Constituency situation, Exports | Every 15 minutes. Drafts replaced, reviewed rows kept | Open, live and edited by hand |

## Housekeeping

| Table | One row is | Written by | Read by | App | Refresh | Schema and status |
|---|---|---|---|---|---|---|
| `pipeline_health` | One check and its result | 22 | none | Data health, and the banner on every page | Every 15 minutes, replaced | Open, live. Also read by the Lakeview dashboard |
| `ea_named_events` | One named storm on one set of dates | 40 | 43 | Event replay | Weekly, replaced | Open, live |
| `data_sources` | One source, with when it was last built | 03, 04, 05, 30, 39, 40, 41, 42, 43, 44 | 43 | Data health | Row per source, replaced | Open, live |
| `job_runs` | One run of a long job | 30, 33, 34, 35, 39 | none | Data health | Added to | Open, live |
| `economics_assumptions` | One assumption and scenario | 38, then by hand | none | Target Area, Economics research | Edited by hand | Open, by hand |

## A table the app draft wants that nothing on main writes

The app's `claude/new-look` branch reads `ea_area_neighbourhoods` in the restricted schema. It would come from a change to job 35 in pull request 146, which was closed without merging. Until that work lands, the draft page has nothing to show.

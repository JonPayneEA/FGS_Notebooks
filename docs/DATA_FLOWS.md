# Data flows

Nine groups of jobs. Each has a diagram, a short account and a table of its jobs. The shapes are explained in [START_HERE.md](START_HERE.md): slanted box for an outside source, plain box for a job, cylinder for an open table, double-sided box for a restricted table, hexagon for the app, dashed arrow for a step done by hand.

Every arrow was read from the notebooks. Jobs 45 to 48 are a **proof of concept**: experimental, and not for use in an incident.

## Every manual step in one place

| Step | Who starts it | What goes stale if nobody does |
|---|---|---|
| `Master_exposure` (33, 34, 35, 39) | By hand | People, homes and sites under each warning area |
| Jobs 29, 30, 31, 32 | By hand | Census, flood rasters, critical sites, responder names |
| Jobs 15, 16 with `WISKI_Mapping.csv` and `Import_Timeseries.csv` | By hand | Gauge names and identifiers |
| Jobs 17, 28, 27 with the thresholds CSV | By hand | Threshold levels in the app |
| Job 44 with a folder of HadUK-Grid files | By hand | Rain gauge reference lines |
| Job 49 | By hand | The test of the forecast against warnings |
| Jobs 02, 08, 12, 24, 43 | By hand, once | Nothing. They fill in the past |
| `UPDATE economics_assumptions` | By hand | Damage figures |
| `status` and `reviewed_by` in `mp_briefing_drafts` | By hand | The record of which drafts a person has read |

Two tables are edited by hand: `economics_assumptions` and `mp_briefing_drafts`. No other table should be.

## 1. The forecast

```mermaid
flowchart LR
    FFC[/"FFC API v3<br/>statements"/]:::src
    J01["01 ingest FGS"]:::job
    J02["02 backfill FGS"]:::job
    STM[("fgs_statements<br/>fgs_risk_polygons<br/>fgs_risk_blocks<br/>fgs_aoc_polygons")]:::open
    BND[("ea_flood_warning_areas<br/>ea_flood_alert_areas<br/>parliamentary_constituencies")]:::open
    J07["07 compute intersections"]:::job
    INT[("fgs_ea_area_intersections<br/>fgs_constituency_intersections")]:::open
    LOG[("fgs_intersections_log")]:::open
    J18["18 FGS changes"]:::job
    CHG[("fgs_constituency_changes<br/>fgs_changes_log<br/>fgs_statement_versions<br/>fgs_amendment_changes")]:::open
    J21["21 constituency exposure"]:::job
    EXP[("fgs_constituency_exposure")]:::open
    J26["26 warning coverage"]:::job
    COV[("ea_warning_fgs_coverage")]:::open
    J49["49 polygon outcomes"]:::job
    OUT[("fgs_polygon_outcomes")]:::open
    APP{{"Flood Planning App"}}:::app
    FFC --> J01 --> STM
    FFC -.-> J02 -.-> STM
    STM --> J07
    BND --> J07
    J07 --> INT --> J18 --> CHG --> APP
    J07 --> LOG
    INT --> J21 --> EXP --> APP
    INT --> J26 --> COV --> APP
    INT -.-> J49 -.-> OUT
    INT --> APP
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

The log row is written after the overlaps, so a statement that failed half way is tried again on the next run. Jobs downstream read only statements that have a log row.

The Flood Guidance Statement (FGS) is the national five-day flood forecast. Job 01 asks for the latest every 15 minutes between 09:00 and 23:00 UTC. If it is new or amended, the job stores the risk polygons first and the statement last. Job 07 then overlays each polygon on the warning areas and constituencies. A warning area counts when the polygon covers at least 25 per cent of it (`config.py:285`). A coastal line is widened by 1,000 m first (`config.py:296`).

| Job | Runs | What it does |
|---|---|---|
| **01** `01_ingest_fgs` | Polling | Stores the latest statement if it is new or amended |
| **02** `02_backfill_fgs` | By hand | Loads past statements from the same API |
| **07** `07_compute_intersections` | Polling | Overlays each statement on warning areas and constituencies |
| **18** `18_fgs_changes` | Polling | Compares the latest statement with the one before, and an amended one with its own first version |
| **21** `21_fgs_constituency_exposure` | Daily | Counts days at each risk level, by constituency and month |
| **26** `26_warning_fgs_coverage` | Daily | Says whether each warning had a forecast polygon over it, and when |
| **49** `49_fgs_polygon_outcomes` | By hand | Says whether a warning followed under each forecast polygon |

Jobs 26 and 49 also read `ea_warning_episodes`. Together they test the forecast: 26 finds the warnings it missed, 49 the polygons that came to nothing.

Users: Overview, Event replay, Previous forecasts, Exposure history, Warnings vs FGS.

## 2. Warnings

```mermaid
flowchart LR
    FEED[/"EA flood warnings API"/]:::src
    FILE[/"Message history file<br/>(parquet, loaded once)"/]:::src
    J11["11 warnings ingest"]:::job
    CUR[("flood_warnings_current")]:::open
    WLOG[("flood_warnings_log")]:::open
    HIST[("ea_warning_messages_history")]:::open
    J25["25 warning history"]:::job
    EPI[("ea_warning_episodes")]:::open
    PER[("ea_warning_periods")]:::open
    APP{{"Flood Planning App"}}:::app
    FEED --> J11
    J11 --> WLOG --> J25
    J11 --> CUR --> J25
    CUR --> APP
    FILE -.-> J25 --> HIST
    J25 --> EPI --> APP
    J25 --> PER
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

The API only shows what is in force now. `flood_warnings_log` is therefore the only record of when a warning started and stopped, and it cannot be rebuilt.

Job 11 compares the live list with the last one it saw and writes a row to the log for each difference: new, changed level, changed message, or closed. Job 25 joins the log to the older message history and works out how long each warning was in force. A warning that drops out of the feed and comes back unchanged is logged again, and job 25 joins the two spells into one (REVIEW W5).

| Job | Runs | What it does |
|---|---|---|
| **11** `11_flood_warnings_ingest` | Polling | Stores warnings in force and logs each change |
| **25** `25_warning_history_periods` | Polling, at most hourly | Start, end and length of every alert and warning |

Users: Constituency situation, Warning history, Frequently warned, EA Area history.

## 3. Gauges and thresholds

### Readings

```mermaid
flowchart LR
    LATEST[/"EA real-time API<br/>latest readings"/]:::src
    ARCH[/"EA daily archive file"/]:::src
    STN[/"EA stations API"/]:::src
    J23["23 live readings"]:::job
    J10["10 daily archive"]:::job
    J08["08 archive backfill"]:::job
    J09["09 measure register"]:::job
    J15["15 stations and measures"]:::job
    LIVE[("ea_rt_readings_live")]:::open
    BRZ[("ea_rt_readings_bronze")]:::open
    REG[("ea_rt_measure_register")]:::open
    STA[("ea_rt_stations<br/>ea_rt_station_measures")]:::open
    VIEW[("views ea_rt_latest<br/>and ea_rt_readings_all")]:::open
    APP{{"Flood Planning App"}}:::app
    LATEST --> J23 --> LIVE --> VIEW --> APP
    ARCH --> J10 --> BRZ --> VIEW
    ARCH -.-> J08 -.-> BRZ
    J10 -->|"new measures"| J09 --> REG --> APP
    STN --> J09
    STN -.-> J15 -.-> STA --> J09
    BRZ --> J09
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Job 10 also deletes each day from the live table once the archive holds it, and only then. If a night's file is late, a later run fetches it, for as long as the EA keeps it: about 28 days (REVIEW W6).

A **measure** is one series at one gauge, such as river level every 15 minutes. The live table holds up to four days. The archive holds everything since the pipeline began. The view `ea_rt_readings_all` joins the two, and the archive wins for any day it holds.

### Names and thresholds

```mermaid
flowchart LR
    MAP[/"WISKI_Mapping.csv<br/>Import_Timeseries.csv"/]:::src
    THR[/"Thresholds CSV"/]:::src
    REG[("ea_rt_measure_register<br/>ea_rt_stations")]:::open
    J16["16 telemetry mapping"]:::job
    TM[("ea_rt_telemetry_mapping")]:::open
    VM[("views ea_rt_measures_mapped<br/>and ea_rt_wiski_lookup")]:::open
    J17["17 thresholds table"]:::job
    TA[["ea_thresholds_all"]]:::restr
    J28["28 link thresholds"]:::job
    LNK[["ea_fw_threshold_gauge_links"]]:::restr
    J27["27 timing validation"]:::job
    VAL[["ea_fw_timing_validation"]]:::restr
    EPI[("ea_warning_episodes<br/>ea_rt_readings_all")]:::open
    APP{{"Flood Planning App"}}:::app
    MAP -.-> J16
    REG -.-> J16 -.-> TM -.-> J28
    TM --> VM --> APP
    THR -.-> J17 -.-> TA -.-> J28
    J28 -.-> LNK --> APP
    LNK -.-> J27 -.-> VAL
    EPI -.-> J27
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Every step here is by hand. No page of the app reads `ea_fw_timing_validation`.

A threshold level only means something in the same **datum** (the height from which a level is measured) as the gauge. Job 28 matches the two and converts where it can. One case is matched without conversion (REVIEW W3).

| Job | Runs | What it does |
|---|---|---|
| **08** `08_ea_rt_archive_back` | By hand | Loads past archive days, up to about 30 days back |
| **09** `09_ea_rt_measure_register` | Called by 10 | Adds new measures with their station details |
| **10** `10_ea_rt_daily_archive` | Daily | Loads yesterday's archive file and trims the live table |
| **15** `15_rt_station_measure_register` | By hand | Loads every station and measure from the stations API |
| **16** `16_build_wiski_lookup` | By hand | Matches the telemetry mapping file to measures |
| **17** `17_build_thresholds_table` | By hand | Loads the thresholds file |
| **23** `23_ea_rt_live_readings` | Polling | Adds the latest reading of every measure |
| **27** `27_fw_timing_validation` | By hand | Compares each threshold crossing with the warning in force |
| **28** `28_link_thresholds_to_gauges` | By hand | Links each warning threshold to a gauge measure |

Users: River and Tidal Levels, Hydrometrics, Gauge value, Target Area.

## 4. Boundaries

```mermaid
flowchart LR
    EAG[/"EA geoservices"/]:::src
    ONS[/"ONS Open Geography"/]:::src
    J03["03 warning areas"]:::job
    J05["05 constituencies"]:::job
    J06["06 area to constituency"]:::job
    J41["41 resilience forums"]:::job
    J42["42 local authorities"]:::job
    J12["12 EA admin areas"]:::job
    FWA[("ea_flood_warning_areas<br/>ea_flood_alert_areas")]:::open
    CON[("parliamentary_constituencies")]:::open
    LK[("ea_area_constituency_lookup")]:::open
    LRF[("lrf_boundaries<br/>ea_area_lrf_lookup")]:::open
    CTY[("ctyua_boundaries<br/>ea_area_ctyua_lookup")]:::open
    ADM[("ea_administrative_areas")]:::open
    APP{{"Flood Planning App"}}:::app
    EAG --> J03 --> FWA --> J06 --> LK --> APP
    ONS --> J05 --> CON --> J06
    FWA --> J41
    ONS --> J41 --> LRF --> APP
    FWA --> J42
    ONS --> J42 --> CTY --> APP
    EAG -.-> J12 -.-> ADM
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Jobs 06, 41 and 42 do the same calculation, which share of a warning area lies in each boundary, against three different boundaries. They are three copies of the code.

| Job | Runs | What it does |
|---|---|---|
| **03** `03_refresh_ea_flood_areas` | Weekly | Replaces the warning and alert area boundaries |
| **05** `05_refresh_boundaries` | Quarterly | Replaces the constituency boundaries |
| **06** `06_compute_lookup` | Weekly and quarterly | Share of each warning area in each constituency |
| **12** `12_ea_area_boundaries_download` | By hand | EA and Natural England administrative areas |
| **41** `41_load_lrf_boundaries` | Weekly | Local Resilience Forum boundaries and shares |
| **42** `42_load_ctyua_boundaries` | Weekly | County and unitary authority boundaries and shares |

Users: every map in the app. `ea_administrative_areas` has no reader.

## 5. Exposure and risk

### The inputs

```mermaid
flowchart LR
    CEN[/"Census 2021<br/>Deprivation 2025"/]:::src
    NAF[/"NaFRA2 flood maps<br/>Flood Zones"/]:::src
    SITES[/"GIAS schools, NHS ODS<br/>OpenStreetMap"/]:::src
    NSUL[/"ONS UPRN lookup<br/>(NSUL)"/]:::src
    J29["29 census, deprivation"]:::job
    J30["30 hazard rasters"]:::job
    J31["31 critical sites"]:::job
    J33["33 address points"]:::job
    OA[("census2021_oa<br/>imd2025_lsoa")]:::open
    HAZ[("hazard_cells_100m<br/>and raster files")]:::open
    CS[["critical_sites"]]:::restr
    PTS[["exposure_address_points"]]:::restr
    CEN -.-> J29 -.-> OA -.-> J33
    NAF -.-> J30 -.-> HAZ -.-> J33
    SITES -.-> J31 -.-> CS
    HAZ -.-> J31
    NSUL -.-> J33 -.-> PTS
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

All dashed: no schedule touches this. `Master_exposure` runs 33 but not 29, 30 or 31.

### The products

```mermaid
flowchart LR
    PTS[["exposure_address_points"]]:::restr
    CS[["critical_sites"]]:::restr
    HAZ[("hazard_cells_100m")]:::open
    BND[("warning areas, constituencies<br/>and district lookup")]:::open
    NAF[/"NaFRA2 band polygons"/]:::src
    J34["34 exposure grid"]:::job
    J35["35 area exposure"]:::job
    J32["32 responder geographies"]:::job
    J39["39 clip bands to areas"]:::job
    GRID[["exposure_grid_100m"]]:::restr
    AREA[["ea_area_exposure and<br/>eight other area tables"]]:::restr
    GEO[["geography_flood_exposure"]]:::restr
    NAM[("responder_geography_names<br/>district_responder_lookup<br/>oa_fire_authority")]:::open
    BANDS[("ea_area_nafra_bands")]:::open
    APP{{"Flood Planning App"}}:::app
    PTS -.-> J34
    CS -.-> J34
    HAZ -.-> J34 -.-> GRID --> APP
    PTS -.-> J35
    CS -.-> J35
    GRID -.-> J35
    BND -.-> J35 -.-> AREA --> APP
    PTS -.-> J32 -.-> GEO
    J32 -.-> NAM -.-> J35
    NAF --> J39 --> BANDS --> APP
    BND --> J39
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Only job 39 is scheduled. Job 03 replaces the warning areas every Sunday, but the people counted under them wait for someone to run job 35.

Each address (a **UPRN**, the unique number for a property) gets an equal share of the people the Census counted in its output area. Job 35 adds up the shares inside each warning area. That is an estimate of residents, not a list of who is there. The nine area tables are `ea_area_exposure`, `ea_area_overlaps`, `ea_area_constituency_exposure`, `ea_area_coverage`, `constituency_flood_exposure`, `ea_area_geographies`, `ea_area_sites`, `constituency_sites` and the job's own checkpoint.

| Job | Runs | What it does |
|---|---|---|
| **29** `29_load_census_deprivation` | By hand | People, households and deprivation by small area |
| **30** `30_build_hazard_rasters` | By hand | Turns flood maps into 10 m grids and 100 m cell shares |
| **31** `31_build_critical_sites` | By hand | Schools, hospitals, GP practices, utilities and other sites |
| **32** `32_build_responder_geographies` | By hand | Names and flood exposure of police, fire, health and council areas |
| **33** `33_build_address_points` | `Master_exposure` | One row per England UPRN with its share of people and its flood band |
| **34** `34_build_exposure_grid` | `Master_exposure` | Adds addresses up into 100 m cells with a risk score |
| **35** `35_build_warning_area_exposure` | `Master_exposure` | People, homes and sites under each warning area |
| **39** `39_clip_nafra_to_areas` | Weekly | Cuts the flood band shapes to each warning area |

Users: Target Area, Warning areas, Coverage gaps, Constituency exposure, Sites at risk.

## 6. Rapid flood guidance

```mermaid
flowchart LR
    RFG[/"FFC API v3<br/>rapid flood guidance"/]:::src
    J36["36 ingest RFG"]:::job
    UPD[("rfg_updates<br/>rfg_polygons")]:::open
    CHK[("rfg_checks")]:::open
    J37["37 RFG exposure"]:::job
    PTS[["exposure_address_points<br/>critical_sites"]]:::restr
    BND[("warning areas<br/>constituencies")]:::open
    OUT[["rfg_polygon_exposure<br/>rfg_polygon_constituencies<br/>rfg_polygon_areas<br/>rfg_polygon_sites"]]:::restr
    APP{{"Flood Planning App"}}:::app
    RFG --> J36 --> UPD --> J37 --> OUT --> APP
    J36 --> CHK --> APP
    PTS --> J37
    BND --> J37
    UPD --> APP
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Job 37 counts an update again when job 36 has stored it again: because it was revised under the same number, or because its polygons have expired (REVIEW W2).

Rapid Flood Guidance (RFG) is the short-notice guidance for surface water flooding. Job 36 runs on every poll and records that it looked, even when there is nothing. Job 37 is called on every poll too, and leaves at once when nothing is owed.

| Job | Runs | What it does |
|---|---|---|
| **36** `36_ingest_rfg` | Polling | Stores the latest rapid flood guidance |
| **37** `37_rfg_exposure` | Polling, after 36 | People, homes and sites under each polygon |

Users: Rapid Flood Guidance, Overview.

## 7. Rainfall and radar

```mermaid
flowchart LR
    HAD[/"HadUK-Grid files"/]:::src
    MAPD[("ea_rt_measures_mapped")]:::open
    J44["44 rain reference"]:::job
    REF[("ea_rain_haduk_daily<br/>ea_rain_reference")]:::open
    RAD[/"Met Office radar bucket"/]:::src
    UKV[/"Met Office UKV bucket"/]:::src
    LID[/"EA flow line files<br/>and hydrology API"/]:::src
    J45["45 radar, trial"]:::job
    J46["46 catchments, trial"]:::job
    J47["47 forecast rain, trial"]:::job
    J48["48 observed rain, trial"]:::job
    RC[("radar_pictures, radar_clusters<br/>radar_cluster_areas, radar_grid_cells")]:::open
    GC[("gauge_catchments<br/>gauge_catchment_cells<br/>river_diagrams")]:::open
    CF[("catchment_rain_forecast<br/>catchment_rain_forecast_runs<br/>rain_map_forecast")]:::open
    CO[("catchment_rain_observed<br/>rain_map_observed")]:::open
    APP{{"App: main reads the reference,<br/>the draft reads the rest"}}:::app
    HAD -.-> J44
    MAPD -.-> J44 -.-> REF --> APP
    RAD --> J45 --> RC -.-> APP
    LID -.-> J46 -.-> GC
    GC --> J47 --> CF -.-> APP
    UKV --> J47
    GC --> J48 --> CO -.-> APP
    RAD --> J48
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

The top row is in use. The other four jobs are the proof of concept. The rain jobs cover Cumbria. The radar and the catchments cover England. Jobs 45, 47 and 48 run every hour on their own schedule, `Rain_pilot_hourly`. Job 46 is by hand. The dashed lines into the app are the draft version, which is not published.

HadUK-Grid is the Met Office's 1 km gridded rainfall record. Job 44 uses it to say what is normal at each rain gauge. In the pilot, job 46 traces the land that drains to each gauge, job 47 gives the forecast rain on it, and job 48 gives the rain that fell.

| Job | Runs | What it does |
|---|---|---|
| **44** `44_build_rain_reference` | By hand | Normal, dry and wet rainfall lines for each rain gauge |
| **45** `45_radar_intense_rain` | Hourly, `Rain_pilot_hourly`. Proof of concept | Finds and tracks clusters of intense rain |
| **46** `46_build_catchments` | By hand. Proof of concept | Traces the catchment of each river gauge in England, and lays each river out as a diagram |
| **47** `47_catchment_rain_forecast` | Hourly, `Rain_pilot_hourly`. Proof of concept | Forecast rain per catchment for every forecast run |
| **48** `48_catchment_rain_observed` | Hourly, `Rain_pilot_hourly`. Proof of concept | Rain that fell per catchment and hour |

Users: Rain gauges on `main`. The draft app on `claude/new-look` reads the pilot tables. Jobs 45 to 48 also read `ea_rt_stations` (45, 46), the warning areas (45), and `ea_rt_readings_all` (48), left off the diagram.

## 8. Products

```mermaid
flowchart LR
    PAR[/"Parliament Members API"/]:::src
    J04["04 MP details"]:::job
    MP[("mp_contact_details")]:::open
    INT[("fgs_constituency_intersections")]:::open
    CUR[("flood_warnings_current")]:::open
    LK[("ea_area_constituency_lookup")]:::open
    CHG[("fgs_constituency_changes")]:::open
    J14["14 forecast contacts"]:::job
    J13["13 warning contacts"]:::job
    FC[("fgs_constituency_mp_contacts")]:::open
    WC[("flood_warning_constituency_contacts")]:::open
    J19["19 situation"]:::job
    SIT[("constituency_flood_situation")]:::open
    J20["20 briefing drafts"]:::job
    J24["24 past drafts"]:::job
    BRF[("mp_briefing_drafts")]:::open
    APP{{"Flood Planning App"}}:::app
    PAR --> J04 --> MP
    MP --> J14
    INT --> J14 --> FC --> J19
    MP --> J13
    CUR --> J13
    LK --> J13 --> WC --> J19
    CHG --> J19 --> SIT --> J20 --> BRF --> APP
    SIT --> APP
    INT -.-> J24 -.-> BRF
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Two routes meet at job 19. The upper starts from the forecast, so an MP can be told before any warning exists. The lower starts from warnings already issued.

| Job | Runs | What it does |
|---|---|---|
| **04** `04_refresh_mp_details` | Weekly | Name, party and public contact details of each MP |
| **13** `13_warning_constituency_contacts` | Polling | Warnings in force, by constituency and MP |
| **14** `14_fgs_constituency_contacts` | Polling | Latest forecast, by constituency and MP |
| **19** `19_constituency_flood_situation` | Polling | One row per constituency: forecast, warnings, MP |
| **20** `20_mp_briefing_drafts` | Polling | Draft briefings. Nothing is sent |
| **24** `24_backfill_mp_briefing_drafts` | By hand | Drafts for past statements, for review |

Users: Constituency situation, My watchlist, Exports, and the Lakeview dashboard in `dashboards/`.

## 9. Housekeeping

```mermaid
flowchart LR
    PROD[("Outputs of the polling jobs<br/>and ea_rt_readings_live")]:::open
    EXP[["Area exposure tables"]]:::restr
    J22["22 pipeline health"]:::job
    HLTH[("pipeline_health")]:::open
    MO[/"Met Office storm pages"/]:::src
    J40["40 named storms"]:::job
    NE[("ea_named_events")]:::open
    J38["38 economics assumptions"]:::job
    ECO[("economics_assumptions")]:::open
    J43["43 missing source notes"]:::job
    DS[("data_sources")]:::open
    JR[("job_runs")]:::open
    BIG["Jobs 30 33 34 35 39"]:::job
    REC["Jobs 03 04 05 30 39 40 41 42 44"]:::job
    APP{{"Flood Planning App"}}:::app
    PROD --> J22
    EXP --> J22 --> HLTH --> APP
    MO --> J40 --> NE --> APP
    J38 -.-> ECO --> APP
    REC --> DS --> APP
    J43 -.-> DS
    BIG --> JR --> APP
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

`data_sources` records what a job built from and when. `job_runs` records the start and end of the long jobs. The app shows both on its Data health page.

| Job | Runs | What it does |
|---|---|---|
| **22** `22_pipeline_health` | Polling | Age and completeness checks. Fails the run if one fails |
| **38** `38_economics_assumptions` | By hand | Adds missing rows to the damage assumptions. Never overwrites |
| **40** `40_load_named_storms` | Weekly | Met Office named storms and their dates |
| **43** `43_record_missing_data_sources` | By hand | Fills gaps in `data_sources` from table history |

## How the main tables join

```mermaid
erDiagram
    fgs_statements ||--o{ fgs_risk_polygons : "statement_id"
    fgs_statements ||--o{ fgs_constituency_intersections : "statement_id"
    fgs_statements ||--o{ fgs_ea_area_intersections : "statement_id"
    parliamentary_constituencies ||--o{ fgs_constituency_intersections : "constituency_id"
    parliamentary_constituencies ||--o| mp_contact_details : "constituency_id"
    parliamentary_constituencies ||--o{ ea_area_constituency_lookup : "constituency_id"
    ea_flood_areas ||--o{ fgs_ea_area_intersections : "ea_area_code"
    ea_flood_areas ||--o{ ea_area_constituency_lookup : "ea_area_code"
    ea_flood_areas ||--o| flood_warnings_current : "flood_area_id"
    ea_flood_areas ||--o| ea_area_exposure : "area_id and kind"
    ea_flood_areas ||--o{ ea_warning_episodes : "ea_area_code"
    ea_warning_episodes ||--o| ea_warning_fgs_coverage : "episode_id"
    ea_flood_areas ||--o{ ea_fw_threshold_gauge_links : "target_area"
    ea_rt_measure_register ||--o{ ea_fw_threshold_gauge_links : "measure_uri"
    ea_rt_measure_register ||--o{ ea_rt_readings_all : "measure_uri"
    rfg_updates ||--o{ rfg_polygons : "update_key"
    rfg_polygons ||--o| rfg_polygon_exposure : "polygon_key"
```

`ea_flood_areas` stands for `ea_flood_warning_areas` and `ea_flood_alert_areas`, which have the same columns. Three keys hold the pipeline together: the statement number, the warning area code and the measure address. Rapid flood guidance joins to the rest only through its exposure tables, by place, not by a shared key. The area code has four names: `ea_area_code`, `flood_area_id`, `area_id` and `target_area`. The label on each line is the name on the right-hand table.

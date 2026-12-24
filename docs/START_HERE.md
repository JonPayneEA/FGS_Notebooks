# Start here

This pipeline collects flood forecasts, flood warnings and river readings for England, works out who and what lies under them, and stores the answers in tables. The Flood Planning App reads those tables. Nothing here issues a warning or sends a message.

It runs on Databricks. A **notebook** is a file of code that runs there. A **job** in this repository is one numbered notebook in `jobs/`. A **master** is a notebook in `master/` that runs several jobs in order.

## The whole pipeline

```mermaid
flowchart LR
    FFC[/"Flood Forecasting Centre API"/]:::src
    EA[/"Environment Agency APIs"/]:::src
    REF[/"Boundaries, MPs, Census, flood maps"/]:::src
    POLL["Every 15 minutes<br/>01 07 11 13 14 18 19 20 22 23 25 36 37"]:::job
    DAY["Every night<br/>10 21 26"]:::job
    WEEK["Weekly and quarterly<br/>03 04 05 06 39 40 41 42"]:::job
    HAND["By hand<br/>29 to 35, 16, 17, 28 and others"]:::job
    FC[("Forecast and warnings tables")]:::open
    RT[("Gauge reading tables")]:::open
    BND[("Boundary and lookup tables")]:::open
    EXP[["People, homes and sites tables"]]:::restr
    APP{{"Flood Planning App"}}:::app
    FFC --> POLL
    EA --> POLL
    EA --> DAY
    REF --> WEEK
    REF -.-> HAND
    POLL --> FC
    POLL --> RT
    DAY --> RT
    DAY --> FC
    WEEK --> BND
    HAND -.-> EXP
    BND --> POLL
    EXP --> POLL
    FC --> APP
    RT --> APP
    BND --> APP
    EXP --> APP
    classDef src fill:#fff3d6,stroke:#8a5a00,color:#000
    classDef job fill:#dbe9ff,stroke:#1f4e9c,color:#000
    classDef open fill:#dff3e3,stroke:#1c6b34,color:#000
    classDef restr fill:#fbdfe0,stroke:#a11d2a,stroke-width:3px,color:#000
    classDef app fill:#ece3fa,stroke:#5b3a9b,color:#000
```

Read it left to right. The people and homes figures on the bottom row are built by hand, so they do not move when the boundaries beside them do. Everything in the forecast row is at most one polling run behind its source.

**Key, used in every diagram here.** Slanted box: an outside source. Plain box: a job. Cylinder: a table anyone with access to the open schema can read. Box with double sides: a table in the restricted schema. Hexagon: the app. Solid arrow: runs on a schedule. Dashed arrow: someone runs it by hand.

## What runs when

| When | Master | What it does |
|---|---|---|
| Every 15 minutes | `Master_polling` | Latest river readings, rapid flood guidance, forecast, warnings, the constituency picture, draft briefings, health checks |
| 23:00 UTC | `Master_daily` | Yesterday's river readings archive, monthly exposure history, warnings against forecast |
| Sunday 02:00 UTC | `Master_weekly` | Warning area boundaries, MPs, storms, forum and authority boundaries, flood bands clipped to areas |
| First day of each quarter, 03:00 UTC | `Master_quarterly` | Constituency boundaries |
| By hand | `Master_exposure` | People, homes and sites under each warning area |

These are the times the notebooks and the scheduling guide give. The schedule itself lives in Databricks, which this review could not see.

## Where to look

| Question | Document |
|---|---|
| Where does this figure come from, step by step? | [DATA_FLOWS.md](DATA_FLOWS.md) |
| What is in this table, and who uses it? | [TABLE_CATALOGUE.md](TABLE_CATALOGUE.md) |
| Whose data is it, and what may we do with it? | [PROVENANCE.md](PROVENANCE.md) |
| What can this figure not tell me? | [LIMITATIONS.md](LIMITATIONS.md) |
| Why was it built this way? | [DECISIONS.md](DECISIONS.md) |
| What runs when, and what happens if it fails? | [SCHEDULING.md](SCHEDULING.md) |
| What could we remove? | [SIMPLIFY.md](SIMPLIFY.md) |
| What data should we add? | [DATA_IMPORTS.md](DATA_IMPORTS.md) |
| What is wrong with it today? | [REVIEW.md](REVIEW.md) |
| How do I check the changes on the review branches? | [CHECK_ON_DATABRICKS.md](CHECK_ON_DATABRICKS.md) |
| Passwords, running the app, what is open | [HANDOVER.md](HANDOVER.md) |
| First set up, and useful queries | [README.md](../README.md) |

## If something looks wrong during an incident

1. Open the Data health page in the app, or the `pipeline_health` table. It names the check that failed.
2. If the health checks themselves are old, `Master_polling` has stopped. Open its last run in Databricks.
3. Before you quote a people count for rapid flood guidance, check `counted_at` in `rfg_polygon_exposure`. It should be later than `ingested_at` for the same update in `rfg_updates`.
4. Read [LIMITATIONS.md](LIMITATIONS.md) for the product you are quoting. It is ordered by how badly each limit could mislead you.

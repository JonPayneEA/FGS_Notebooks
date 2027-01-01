# Limitations

What the figures cannot tell you. Grouped by product. Within each group the first is the one most likely to mislead someone during an incident.

Two kinds are mixed here on purpose, because they feel the same to the person reading the screen. Some are **faults** that can be fixed: they carry a link to a finding in [REVIEW.md](REVIEW.md). The rest are **limits** of the data or the method, and they will still be there when every fault is fixed.

## Rapid flood guidance

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **A count is made again only when the update changes.** Fault W2, fixed on this branch | Counts made before the fix can be out of date until job 37 next runs | Updates revised after they were counted | Nothing more, once it has run |
| Census residents, not people present | A town centre at noon or a festival field shows too few. A business park shows none | Not known. Worst by day, in cities, and in holiday areas in summer | Workplace and daytime population data. None is imported |
| No forecast depth or timing for a street | The polygon says where flooding is possible, not which homes will flood | Always | Nothing in this feed would |
| "No guidance" and a dead feed look alike in `rfg_updates` | Quiet can be mistaken for safe | Only if nobody looks at the time of the last check | Read `rfg_checks`, which the page shows |

## Flood warnings in force

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **Up to 15 minutes old when all is well, and up to 43 minutes later still when other steps are slow.** Fault F1 | A new severe warning may not be on the page yet | Usually minutes. The worst case adds up the time limits of the steps in front | Move warnings to the front of the run |
| **A partial reply from the feed closes warnings.** Fault F2 | Warnings in force vanish from the app until the next good poll | Not seen. Possible on any poll | Refuse a sudden large drop unless a second call agrees |
| Warning times are read as UTC | From April to October a time may be an hour out. Suspected, finding W12 | One hour, if at all | Compare one summer warning with the EA website |
| A warning whose area is missing from the lookup drops out of the constituency tables | An MP's page misses a warning | Normally none. The health check counts them | Refresh areas when an unknown code appears |

Use the Environment Agency's own service for any decision about a live warning. This is a copy.

## The forecast

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **Statements worked out before this fix show linked coastal warning areas on the first day only.** Fault W8, fixed for new statements | An old three-day coastal risk shows fewer areas on days two and three | Every multi-day coastal shape stored before the fix. Number not known | Run job 07 again for them, if you want history changed |
| A re-issue between 23:00 and 09:00 UTC would wait until 09:00 | An overnight upgrade would be missed for up to ten hours | Not expected: the statement is not re-issued overnight. Finding F15 | Nothing needed |
| An amendment is compared with the first version this pipeline saw | A statement amended before the first poll read it has no earlier version here. The app does not show the comparison yet | Rare | Nothing for the first. A change to the app for the second |
| Early in the day, the latest statement is yesterday's | The "worst day" can already be past | Each morning until the new statement lands. Finding W9 | Leave out past days |
| The forecast is broad | A constituency is flagged if a risk shape touches at least a tiny part of it. It does not mean flooding is expected there | By design | Nothing. Say so when quoting |
| A warning area needs 25 per cent cover to count | An area the shape clips by a fifth is left out | By design. `config.py:285` | A lower setting would flag more areas |
| Coastal lines are widened by 1,000 m | Some constituencies just inland are flagged | By design. `config.py:296` | An exact coastal shape, which the feed does not give |
| Risk words are our own table | Words on old statements may not be those issued at the time | Suspected for statements before the 2026 change. Finding W10 | Check one old statement against its PDF |

## River and tidal levels

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **Some thresholds may be drawn at the wrong height.** Fault W3 | A river can look tens of metres below its warning level when it is not | Only links marked `alias` from a threshold in mAOD. A query in REVIEW counts them | Convert, or leave unlinked |
| **Days lost before this fix are still missing.** Fault W6, fixed for new nights | A 24-hour gap in a chart, with no message | One day for each late file. A query in REVIEW finds them. Job 10 now fetches any the EA still holds, about 28 days | Nothing recovers an older one |
| Readings arrive late from some sites | A level can be hours old while the page looks live | Varies by gauge. Many send data once or twice a day outside floods | Show the time of each reading, which the app does |
| No forecast | The page shows what has happened, not what is next | Always | River forecasts are not in this pipeline |
| Thresholds are from February 2026 | A level changed since then is drawn in its old place | Not known | A new file, and a check on its age |
| Raw telemetry | A stuck or faulty sensor is shown as true | Not known | The Hydrology API holds checked values, later |

## People, homes and sites under a warning area

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **They do not refresh when you ask for a full rebuild.** Fault W1 | You think new data is in. It is not | Every rebuild since the first | Replace tiles, not skip them |
| **Counts made before this fix may read "no risk" where no map was loaded.** Fault W7: jobs 31 and 33 now stop instead | An old zero for surface water or rivers may mean nobody loaded the map | Any tile or source not loaded. A query in REVIEW checks | Run 30, then 33 to 35, if the query finds any |
| Areas refresh weekly, people counts by hand | A new warning area has a shape and no people | Since the last run of `Master_exposure`. Finding F16 | Run job 35 when the areas change |
| People are spread evenly over addresses | A block of flats and a warehouse each get a share. Shops and offices are counted as homes | Largest in town centres. Not measured | An address product that marks homes |
| Census night, March 2021 | New estates have too few people or none. The Census was in lockdown, so students and second homes are odd | Five years of building | No quick fix. The population is due again in 2031 |
| Flood bands are long-term chances | They say how likely a place is to flood over many years, not what this river will do tonight | Always | A live inundation model, which is not here |
| Basement flats, upper floors and doorstep heights are unknown | "In the flood zone" is not "will be wet inside" | Always | Property-level data. Not open |
| Areas overlap | Adding up two areas counts people twice | `ea_area_overlaps` says how much | Use `ea_area_coverage` for totals |

## Critical sites

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **A failed source is filled from its last good copy.** Fault W4, fixed on this branch | Sites from that source may be out of date. The job prints the date of the copy | All sites from that source | Run job 31 again when the source is back |
| Care homes are badly under-counted | People least able to move are missing | 3,918 held, about 15,000 expected | The Care Quality Commission directory. See [DATA_IMPORTS.md](DATA_IMPORTS.md) |
| Sites are one point at a postcode | A hospital campus half in a band shows as in or out | Hundreds of metres for large sites | Building outlines |
| Interim sources, some volunteer-made | Closed sites remain, new ones are absent | Not known | One maintained national source |

## Damage figures

| What | Effect | How big | What would fix it |
|---|---|---|---|
| They are not a forecast of loss | A yearly average, quoted during a flood, is simply the wrong number | Always | Do not quote it in an incident |
| The chance used for the High band is a judgement | It drives most of the total | 4 per cent, with a ceiling of 10. A table built earlier keeps 5 until edited | Agreement from an economist |
| Homes include every address | As above | Overstates | As above |

## Rain

| What | Effect | How big | What would fix it |
|---|---|---|---|
| Gauges are sparse | A summer storm can fall between them | Always. Worst for surface water | Radar, in the trial |
| The reference is the 1 km cell, not the gauge | A gauge in a valley is compared with an average that includes the hill | Not measured | Records from the gauge itself |
| Nothing says how wet the ground is | The same rain floods in January and not in July | Large | Soil moisture. See [DATA_IMPORTS.md](DATA_IMPORTS.md) |
| Trial only: one forecast run, no spread | It does not say how sure the forecast is | Always | An ensemble, later |
| Trial only: catchments traced from ground shape | Culverts, pumps and transfers are invisible. The flow lines stop where a river turns tidal, and a gauge below that is marked doubtful | 742 of 816 checked gauges in England within 10 per cent, in a trial of job 46 away from Databricks | A hydrologist's eye |
| Trial only: one missed poll leaves an hour with no gauge figure | Job 48 needs all four quarter hours. Until the archive lands, a day or two later, it falls back on the radar for that hour, and says so in `method` | Not known. A query in CHECK_ON_DATABRICKS counts it | Fetch the last few hours of rain at each poll |

## Warning history

| What | Effect | How big | What would fix it |
|---|---|---|---|
| **Returns missed before this fix are still recorded as ended.** Fault W5, fixed for new polls | The length of those warnings is cut short | Every flicker in the feed before the fix. Not known | The message history file, for the dates it covers |
| Two records are joined | The file and the live log were made in different ways | At the join in 2026 | Mark which side each row came from |
| One rise of a river can give several timing rows, where its gauge serves several areas | Adding up rows counts that rise more than once | By design, since finding W11 was fixed | Count distinct gauges and times |
| Jobs 26 and 49 test the forecast against warnings, not floods | A warning can be issued with no flood, and a flood can come with no warning | By design. Surface water cannot be tested at all | Compare with recorded floods |

## MPs and briefings

| What | Effect | How big | What would fix it |
|---|---|---|---|
| Drafts rest on every limit above | A confident sentence can carry a weak number | Always | A person reads each before use. Nothing is sent |
| MPs refresh weekly | A by-election result can be a week late | Days | Run job 04 by hand |
| England data, UK constituencies | Wales, Scotland and Northern Ireland show no warnings. That is a gap, not good news | Always | Other agencies' feeds |

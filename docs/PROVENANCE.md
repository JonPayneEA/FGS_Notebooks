# Provenance

Where every figure starts. One entry per outside source, numbered S01 to S33.

**How each fact was checked.** The review could open pages on `environment.data.gov.uk`. The network rules of the session it ran in blocked most other publishers. So each licence is marked:

- **opened**: I read the publisher's own page on 24 December 2026.
- **search extract**: I saw the publisher's words in a search result on that date, but did not open the page.
- **from the code**: a comment in this repository says so.
- **unchecked**: nobody has confirmed it here. Check before you publish anything that rests on it.

"Attribution" is the wording a publisher asks you to show. Where the wording is not known, the entry says so. OGL is the Open Government Licence version 3, which allows any use with attribution.

The app shows an OGL notice, an Environment Agency real-time notice and a HadUK-Grid notice (`design.R:700`, `guide.R:636`, `guide.R:709`). It does not appear to carry an OpenStreetMap notice for the critical sites taken from there.

## Forecast and warnings

### S01 Flood Guidance Statement, FFC API v3

- **Publisher:** Flood Forecasting Centre, a partnership of the Met Office and the Environment Agency. `api.ffc-environment-agency.fgs.metoffice.gov.uk`, path in `config.py:193`.
- **Licence:** unchecked. The app credits Crown copyright.
- **Arrives:** jobs 01 and 02, with a key held as a secret. New each morning, and again when the risk changes.
- **What we do:** store shapes and risk positions, then overlay them on areas and constituencies. The word for each risk position comes from our own table (`utils/helpers.py:37`), not from the feed.
- **If it stops or changes:** the forecast stands still. Health warns at 30 hours and fails at 54. If the publisher changes the risk words, ours do not follow. That appears to have happened in 2026 (REVIEW W10).

### S02 Rapid Flood Guidance, FFC API v3

- **Publisher:** as S01, path `/api/public/v3/rfg`, `config.py:195`.
- **Licence:** unchecked.
- **Arrives:** job 36 every 15 minutes.
- **What we do:** store each update and its polygons, then count people and sites under them.
- **If it stops or changes:** `rfg_checks` shows the time of the last look. Quiet and broken look the same in `rfg_updates`, so read `rfg_checks` first.

### S03 Flood warnings and alerts, EA real-time API

- **Publisher:** Environment Agency. [API reference](https://environment.data.gov.uk/flood-monitoring/doc/reference). `/id/floods`.
- **Licence:** OGL, no registration. **Opened.** Attribution: "this uses Environment Agency flood and river level data from the real-time data API (Beta)".
- **Arrives:** job 11 every 15 minutes, which is how often it updates. The publisher calls it a beta service.
- **What we do:** store what is in force and log each change.
- **If it stops or changes:** a failed call leaves the old warnings in place. An empty or cut-short reply is taken at its word and closes warnings (REVIEW F2).

### S04 Warning message history file

- **Publisher:** Environment Agency, from its warning system. Internal file `2026_06_08_All_Messages_FWIS.parquet`, named in job 25.
- **Licence:** internal. Terms not known.
- **Arrives:** loaded by hand, once. It does not change.
- **What we do:** clean it and join it to our own log, which starts later.
- **If it is lost:** `ea_warning_messages_history` holds the copy. Who supplied the file is not recorded.

## Gauges and thresholds

### S05 Latest readings, EA real-time API

- **Publisher:** Environment Agency. [API reference](https://environment.data.gov.uk/flood-monitoring/doc/reference). `/data/readings?latest`.
- **Licence:** OGL. **Opened.** Attribution as S03.
- **Arrives:** job 23 every 15 minutes, in pages of 10,000, the publisher's hard limit.
- **What we do:** add readings we do not hold.
- **If it stops or changes:** a reply with fewer than 1,000 measures is refused (`config.py:184`). Health warns after one hour and never fails.

### S06 Daily readings archive, EA real-time API

- **Publisher:** Environment Agency. `/flood-monitoring/archive/readings-full-<date>.csv`.
- **Licence:** OGL. **Opened.** Attribution as S03.
- **Arrives:** job 10 at 23:00 UTC for the day before. Job 08 for past days. Files reach back about 30 days, from the code.
- **What we do:** store as given. A value that is not a single number becomes blank.
- **If it stops or changes:** a late file is asked for again each night for 28 days.

### S07 Stations and measures, EA real-time API

- **Publisher:** Environment Agency. `/id/stations` and `/id/measures`.
- **Licence:** OGL. **Opened.** Attribution as S03.
- **Arrives:** job 09 for a new measure, job 15 by hand for all.
- **What we do:** give each measure its name, river and position.
- **If it stops or changes:** new gauges appear without a name.

### S08 Telemetry mapping and import list

- **Publisher:** internal. `WISKI_Mapping.csv` and `Import_Timeseries.csv` in the open volume, `config.py:171` and `config.py:176`.
- **Licence:** internal. Terms not known. Owner not recorded.
- **Arrives:** uploaded by hand. Version and date not recorded in the file name.
- **What we do:** match each line to a measure in the public API.
- **If it changes shape:** job 16 fails or matches fewer lines, and prints the count.

### S09 Flood warning thresholds

- **Publisher:** Environment Agency, internal. `2026_02_01_EA_Thresholds.csv` in the restricted volume, `config.py:172`. An optional `unit_aliases.csv` sits beside it.
- **Licence:** internal and restricted. Terms not known.
- **Arrives:** uploaded by hand. The file is dated 1 February 2026.
- **What we do:** link each threshold to a gauge measure and move it to the gauge's datum where possible.
- **If it goes stale:** the app keeps drawing the old levels, with no age check.

## Boundaries and people in office

### S10 Flood warning and alert areas

- **Publisher:** Environment Agency geoservices. Addresses in `config.py:328` and `config.py:333`.
- **Licence:** OGL is likely, as for the EA's other open datasets. Unchecked for this layer.
- **Arrives:** job 03 weekly. The publisher's own update rate: unchecked.
- **What we do:** store shapes, codes and the parent alert area. A much smaller reply is refused.
- **If it stops or changes:** the old boundaries stay. The service has timed out before: the weekly run failed with a 504 on 17 November 2026 and pull request 113 added retries.

### S11 EA administrative areas

- **Publisher:** Environment Agency geoservices, address in job 12.
- **Licence:** unchecked.
- **Arrives:** job 12, by hand, once.
- **What we do:** store as given. Nothing reads it.
- **If it stops:** nothing breaks.

### S12 Parliamentary constituencies

- **Publisher:** Office for National Statistics (ONS) Open Geography. July 2024 boundaries, generalised to 20 m. `config.py:344`.
- **Licence:** OGL, with an Ordnance Survey credit. Unchecked wording.
- **Arrives:** job 05 quarterly. Changes only with a boundary review.
- **What we do:** store shapes. Fewer than 600 is refused.
- **If it changes:** the web address names the edition, so new boundaries need a new address in `config.py`.

### S13 Local Resilience Forum boundaries

- **Publisher:** ONS Open Geography. `config.py:361`. The job tries several editions and records the one it used. The December 2017 file is the last resort.
- **Licence:** as S12. Unchecked wording.
- **Arrives:** job 41 weekly.
- **What we do:** store shapes and the share of each warning area in each forum.
- **If it stops:** the old table stays. The weekly run prints the failure and still ends as a success.

### S14 Counties and unitary authorities

- **Publisher:** ONS Open Geography, December 2024. `config.py:377`.
- **Licence:** as S12. Unchecked wording.
- **Arrives:** job 42 weekly.
- **What we do:** as S13.
- **If it stops:** as S13.

### S15 MPs

- **Publisher:** UK Parliament, Members API, `members-api.parliament.uk`.
- **Licence:** Open Parliament Licence is expected. Unchecked.
- **Arrives:** job 04 weekly, about 650 calls, one per MP.
- **What we do:** store names, party and public contact details. Fewer than 600 is refused.
- **If it stops:** the old MPs stay, and the rest of the weekly run does not happen (REVIEW F3).

### S16 Fire and combined authority files

- **Publisher:** ONS, saved as files and given to job 32 through two boxes on the notebook.
- **Licence:** as S12. Unchecked wording.
- **Arrives:** by hand. **The file paths are not recorded anywhere.**
- **What we do:** give each output area a fire authority and each district a combined authority.
- **If the boxes are left blank on a re-run:** the fire and combined authority rows vanish from the exposure table (REVIEW F9).

## Exposure

### S17 Census 2021

- **Publisher:** ONS, through Nomis bulk files. Tables TS001, TS007a, TS037, TS038, TS041, TS045.
- **Licence:** OGL, from the code (job 29).
- **Arrives:** job 29, by hand. The next Census is due in 2031.
- **What we do:** share the people in each output area equally among its addresses.
- **If it changes shape:** job 29 looks columns up by name and stops if one is missing.

### S18 English Indices of Deprivation 2025

- **Publisher:** Ministry of Housing, Communities and Local Government, on GOV.UK. File 7.
- **Licence:** OGL, from the code (job 29).
- **Arrives:** job 29 finds the link on the page, by hand.
- **What we do:** give each address its area's score and decile.
- **If it changes:** the link finder has broken once before (pull request 73).

### S19 NaFRA2 Risk of Flooding from Rivers and Sea

- **Publisher:** Environment Agency. Read from the platform volume of Defra data. Snapshot **14 November 2025**, fixed on purpose in pull request 124, because the delivery dated 13 November 2026 held 28 files and not 83.
- **Licence:** OGL for the open product, search extract from [the data.gov.uk record](https://www.data.gov.uk/dataset/50545819-8149-4999-9d9f-c082e7234257/risk-of-flooding-from-rivers-and-sea-key-summary-information), which is a related summary. Attribution credits OS and UKCEH as well as the EA. Confirm wording for the polygons.
- **Arrives:** jobs 30 by hand and 39 weekly.
- **What we do:** paint the four bands on a 10 m grid, then look each address up.
- **If a new snapshot is chosen:** job 30 skips every tile it has already done, so nothing changes unless `resume` is set to `no` (REVIEW F6).

### S20 NaFRA2 Risk of Flooding from Surface Water

- **Publisher:** Environment Agency, same platform volume.
- **Licence:** OGL is likely. Unchecked.
- **Arrives:** job 30, only when someone picks this source.
- **What we do:** as S19.
- **If it was never run:** jobs 31 and 33 stop and say so, unless told to carry on with zero.

### S21 Flood Zones 2 and 3

- **Publisher:** Environment Agency, Flood Map for Planning, platform volume.
- **Licence:** marked "to confirm" in the exposure plan. Still unchecked.
- **Arrives:** job 30, by hand.
- **What we do:** as S19.
- **If it stops:** the flood zone columns go stale.

### S22 National Statistics UPRN Lookup

- **Publisher:** ONS Open Geography, platform volume. Gives every property number, its position and its output area.
- **Licence:** OGL with OS and Royal Mail credits is expected. Unchecked. Address-level, so results stay in the restricted schema.
- **Arrives:** job 33, by hand. The version used is not recorded in the table.
- **What we do:** treat each England UPRN as one address. It does not say which are homes.
- **If a new one arrives:** `Master_exposure` will not use it (REVIEW W1).

### S23 Postcode directory and area lookups

- **Publisher:** ONS Open Geography, platform volume: ONS Postcode Directory, output areas, districts and counties.
- **Licence:** as S22. Unchecked.
- **Arrives:** jobs 31, 32 and 33, by hand.
- **What we do:** place sites by postcode and name areas.
- **If it moves:** the jobs stop with a message naming the path.

### S24 Schools, Get Information About Schools

- **Publisher:** Department for Education. The daily extract, fetched in job 31.
- **Licence:** OGL is expected. Unchecked.
- **Arrives:** job 31, by hand.
- **What we do:** keep open schools and place them.
- **If the download fails:** the last good copy is used, and the job prints its date.

### S25 NHS Organisation Data Service

- **Publisher:** NHS England. `directory.spineservices.nhs.uk`, the ORD API, `utils/critical_sites.py`.
- **Licence:** unchecked.
- **Arrives:** job 31, by hand.
- **What we do:** hospitals and GP practices, placed by postcode.
- **If it stops:** this one has a date. NHS England says the API's retirement has moved to **September 2027** and points to its newer FHIR terminology service. Search extract from [the ODS news page](https://digital.nhs.uk/services/organisation-data-service/news-and-alerts/latest-news).

### S26 OpenStreetMap

- **Publisher:** OpenStreetMap contributors. UK extract in a platform volume.
- **Licence:** Open Database Licence, which asks for a credit and may ask for derived databases to be shared alike. Unchecked, and **the position for a mixed table should be confirmed**.
- **Arrives:** job 31, by hand.
- **What we do:** police and fire stations, utilities, care homes and others.
- **If it goes stale:** sites close and nobody notices. It holds 3,918 care homes where about 15,000 are expected, from the notes in pull request 87.

## Rainfall and events

### S27 HadUK-Grid daily rainfall

- **Publisher:** Met Office, 1 km grid. Files in a folder given to job 44. **The path is not recorded.**
- **Licence:** OGL, from the code (job 44) and shown in the app.
- **Arrives:** by hand. A new year is added annually: unchecked.
- **What we do:** work out normal, dry and wet lines for each rain gauge, 1991 to 2020.
- **If it goes stale:** the lines stay valid. They are a fixed reference.

### S28 Met Office named storms

- **Publisher:** Met Office, UK Storm Centre web pages.
- **Licence:** unchecked. These are web pages, not a data service.
- **Arrives:** job 40 weekly, by reading the page.
- **What we do:** store the storm name, dates and the agency that named it.
- **If the page changes:** the job stops, and jobs 41, 42 and 39 after it do not run (REVIEW F3).

## Inputs people make

### S29 Economics assumptions

- **Publisher:** ourselves. Values and their sources are typed into `economics_assumptions`.
- **Licence:** depends on the source of each value. The Multi-Coloured Manual, named in job 38, is a licensed publication: check before showing its figures.
- **Arrives:** by hand.
- **What we do:** the app multiplies them by homes in each band.
- **If someone mistypes:** job 38's checks catch it only when someone runs job 38.

## Used only by the proof of concept, jobs 45 to 48

### S30 Met Office radar

- **Publisher:** Met Office on AWS Open Data. 1 km rain rate every 15 minutes, about two years.
- **Licence:** CC BY-SA 4.0, from the code. The Met Office describes these buckets as for research and evaluation, unsupported, and not for critical business. Search extract from [its data channels page](https://www.metoffice.gov.uk/services/data/external-data-channels). See [DATA_IMPORTS.md](DATA_IMPORTS.md#the-met-office-licence-question).
- **Arrives:** jobs 45 and 48.
- **What we do:** find clusters of intense rain, and fill gaps between gauges.
- **If it stops:** the job raises an error.

### S31 Met Office UKV forecast

- **Publisher:** Met Office on AWS Open Data. 2 km forecast, every hour. [Registry entry](https://registry.opendata.aws/met-office-uk-deterministic/).
- **Licence:** as S30.
- **Arrives:** job 47.
- **What we do:** average the rain over each catchment.
- **If it stops:** the job raises an error.

### S32 EA flow lines and watersheds

- **Publisher:** Environment Agency, made from lidar (laser height survey). The platform holds a copy of all England, as files.
- **Licence:** OGL, from the code (job 46).
- **Arrives:** job 46, by hand, reads the platform's files (`FLOW_LINES_DIR` in `config.py`). On 31 December 2026 they held the same number of rows as the open map service: 13,592,904 lines and 332,835 watershed pieces.
- **What we do:** trace the land that drains to each gauge.
- **If it stops:** the catchments already traced stay.

### S33 EA Hydrology API

- **Publisher:** Environment Agency. [API reference](https://environment.data.gov.uk/hydrology/doc/reference).
- **Licence:** OGL. **Opened.**
- **Arrives:** job 46 reads published catchment areas only.
- **What we do:** check our traced area against the published one.
- **If it stops:** outlines are marked unchecked.

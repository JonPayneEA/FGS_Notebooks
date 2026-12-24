# Data worth importing

What else could this pipeline read, what would it tell us, and is it worth the trouble? Nothing here has been imported.

**How to read an entry.** The mark after each fact says how it was checked on 24 December 2026.

- **[O]** opened: I read the publisher's own page or called its service.
- **[E]** extract: I saw the publisher's words in a search result. The site itself was blocked from this session.
- **[U]** unchecked: from general knowledge. Confirm it before relying on it.

Effort: S is a day or so, M is a week, L is longer. A rank is given across all groups, 1 being the most useful for the effort. All sizes are rough and unchecked unless marked.

## Import these five first

1. **Care homes from the Care Quality Commission.** We hold 3,918. About 15,000 are expected. These are the people least able to leave in a hurry, and the gap makes the Sites at risk page wrong today. A day's work, after one check of the licence.
2. **Recorded Flood Outlines.** "Has this place flooded before?" is the first question anyone asks and we cannot answer it. Open licence, one file, four updates a year.
3. **Met Office severe weather warnings.** The rain warning often comes before the flood warning. Free, live, and small. It puts the two on one page.
4. **Groundwater and checked flows from the EA Hydrology API.** Chalk rivers flood from below over weeks. We show no groundwater today. We already use this API in the pilot.
5. **Soil moisture from COSMOS-UK.** The same 40 mm of rain does nothing in July and floods in January. About 50 sites, live, open. It is thin, but it breaks a deadlock: the handover note has parked wetness until a source is chosen.

In that order because 1 corrects something wrong, 2 and 3 are cheap and answer common questions, and 4 and 5 need some science before anyone should read them in anger.

## What we already import

Before adding, use what is here. The full list is in [PROVENANCE.md](PROVENANCE.md).

| Held | More in the same source, not used |
|---|---|
| Flood Guidance Statement and rapid flood guidance | The statement's text sections and the public forecast wording: not known how much we store |
| Latest readings and archive for level, flow, rain, tide, wind, temperature | Tide gauges are already in the readings. No product compares them with the predicted tide |
| Flood warnings and areas | `/id/3dayforecast` in the same API [O]. The Flood Guidance Statement covers it better |
| Hydrology API: catchment areas only | Flows, levels, rain and groundwater, checked and long. Rank 4 |
| UKV forecast: rain only (pilot) | The same bucket holds snow, gusts, lightning and temperature. Rank 9 |
| Radar rain rate (pilot) | Nothing more |
| HadUK-Grid daily rain | Monthly and seasonal grids, temperature. Of little use here |
| NaFRA2 bands | Depth bands and the climate change version. Rank 11 and 26 |
| Census 2021 | Car ownership, language, household type. Rank 17 |
| OpenStreetMap | Roads, bridges, railways, caravan parks. Rank 16 |

## Rain and weather

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 3 | **Severe weather warnings**, Met Office [DataHub](https://datahub.metoffice.gov.uk/docs/g/category/warnings/overview) | Is there a rain, snow or wind warning over this area now? Overview, briefings | UK. Live: the publisher suggests asking every minute [E] | Free, sign-up, 20,000 calls a day, own licence with set wording [E] | Feed with GeoJSON shapes. Tiny | Nothing. Warnings are broad | S | **Import now**, once the terms are read |
| 9 | **More from UKV**, Met Office [on AWS](https://registry.opendata.aws/met-office-uk-deterministic/) | Is snow about to melt? Will wind drive waves? Catchment rain page | UK, 2 km, hourly runs, two years kept [E] | CC BY-SA, no sign-up, research use [E]. See below | Files already read by job 47. A few MB a field | Nothing. Same licence trouble | S | **Worth a trial**, only if the pilot goes on |
| 13 | **Radar at 1 km**, Met Office on AWS | Is a storm over this town now? Rapid flood guidance | UK, 15 minutes, two years, from job 45 | As above | Already written, job 45 | Fills between gauges. Reads high in hail | S to schedule | **Worth a trial**. It is the pilot |
| 15 | **CEH-GEAR hourly**, UKCEH [v2](https://catalogue.ceh.ac.uk/id/fc9423d6-3d54-467f-bb2b-fc7357a3941f) | How rare was that hour of rain? Rain gauges, Event replay | Great Britain, 1 km, 1990 to 2016 [E] | OGL on the record, though the daily product has its own licence [E] | NetCDF, tens of GB | HadUK-Grid is daily, this is hourly. Stops in 2016 | M | **Later** |
| 18 | **Land observations**, Met Office [DataHub](https://datahub.metoffice.gov.uk/pricing/observations) | Wind, temperature and rain at official stations | UK stations, recent past only [E] | Paid by number of calls [E] | API. Small | Largely duplicates EA rain gauges | S | **No**, unless wind is needed |
| 20 | **FEH rainfall**, UKCEH [FEH Web Service](https://fehweb.ceh.ac.uk/Home/Pricing) | Was that a 1 in 100 storm? Rain gauges, Event replay | UK, any point or catchment | Paid: 2 credits a point, 10 a catchment, from £2.95 a credit falling with volume [E] | By hand, one place at a time | The accepted standard. Terms for showing results: [U] | M | **Later**. Ask if the organisation already holds it |
| 22 | **MOGREPS-UK**, Met Office on AWS | How sure is the forecast? | UK, 2 km, several members [U] | As UKV | Many times UKV's size | Adds a range to one line. Heavy, and same licence | L | **Later**, as you have already ruled |
| 32 | **ERA5-Land**, ECMWF [Copernicus](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land) | What was the soil like before past floods? Event replay | World, 9 km, hourly from 1950, soil to 289 cm. **About 5 days late**, final after 2 to 3 months [E] | CC BY 4.0, sign-up [E] | API, slow queue. A few GB for England | HadUK-Grid is better for rain. **Cannot support a live flood**: it arrives after the event | M | **Later**, for past events only |

### The Met Office licence question

`UPCOMING.md:75` says the AWS forecast feeds are non-commercial. Jobs 45 and 47 say CC BY-SA 4.0. **The jobs are right about today's buckets and the plan is right about the risk.**

- An older Met Office entry on AWS was non-commercial and has been retired [E]. That is probably where the line in the plan came from.
- The current entry is CC BY-SA [E]. That allows any use, commercial too. It asks for a credit, and asks that anything adapted from the data is shared on the same terms.
- The Met Office says the feed is for research and evaluation, comes with no support, and is not for critical business [E].

So the licence lets you use it. The service does not let you depend on it. A page may show it, marked as experimental. No decision in an incident should wait on it. For live use, ask the Met Office for the supported feed. The organisation may already have one through the Flood Forecasting Centre: that is a question for you. The "share alike" condition also needs a view before figures made from this data are mixed with restricted ones.

## Ground wetness

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 4 | **Groundwater levels and checked river data**, EA [Hydrology API](https://environment.data.gov.uk/hydrology/doc/reference) | Is the aquifer high? Was that level a record? River levels, Target Area | England. On the day: 3,617 groundwater stations, 2,638 level, 1,106 flow, 995 rain [O]. Long records. Delay varies by site [U] | OGL, no sign-up [O] | API, 100,000 rows a call [O]. A few GB for all history | Extends the 30-day archive back by years. Units and datums need care | M | **Import now**, starting with groundwater |
| 5 | **COSMOS-UK**, UKCEH [API](https://cosmos-api.ceh.ac.uk) | How wet is the soil now, against normal? Overview, briefings | About 50 UK sites (sources say 40 to 51), from 2013 [U], near real time [E] | OGL [E] | API. Tiny | Nothing. Few sites, and one field is not a catchment | S | **Import now** as a guide, not a forecast |
| 10 | **Soil Water Index, 1 km**, Copernicus [Land service](https://land.copernicus.eu/en/products/soil-moisture/daily-soil-water-index-europe-1km-v2) | How wet is this catchment, everywhere? | Europe, 1 km, daily. Version 2 from July 2025, version 1 from 2015 [E]. 12 hours or 2 days late: the publisher's pages disagree [E] | Free, any use, sign-up [E] | Files. Under 1 GB a year for England | Fills between COSMOS sites. Poor under trees, snow and in towns | M | **Worth a trial** against COSMOS |
| 28 | **NASA SMAP** soil moisture | As above | World, 9 km or coarser, 2 to 3 days late [U] | Open, sign-up [U] | Files | The Copernicus index is finer | M | **No** |
| 24 | **Groundwater flooding susceptibility**, [BGS](https://www.bgs.ac.uk/datasets/groundwater-flooding/) | Could this street flood from below? Target Area | Great Britain, 1:50,000 [E]. Fixed | Paid: £0.35 per km² listed, plus fees [E]. England is about 130,000 km² | GIS polygons | NaFRA2 leaves groundwater out. Shows where it could happen, not how likely | S | **Later**. Ask if the organisation holds it |

## Rivers, tides, surge and waves

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 7 | **Tide gauges**, EA [tide API](https://environment.data.gov.uk/flood-monitoring/doc/tidegauge) and [BODC](https://www.bodc.ac.uk/data/hosted_data_systems/sea_level/uk_tide_gauge_network/) | How high is the sea above the predicted tide? River and Tidal Levels | UK network, 15 minutes [E]. Checked data back to 1993 at 15 minutes, hourly before [E] | EA: OGL. BODC: free checked archive with sign-up, charges for recent processed data [E] | Live levels are **already in our readings**. Predictions are the missing half | Nothing. Needs tide predictions, whose terms are [U] | S for the archive, M for surge | **Worth a trial** |
| 14 | **Wave buoys**, Cefas [WaveNet](https://www.cefas.co.uk/data-and-publications/wavenet/data-policy/) | Will waves overtop the wall? Coastal areas | About the UK coast, near live [E] | OGL by its policy, though one catalogue entry has no licence set [E] | API: [U]. Tiny | Nothing. A buoy offshore is not the beach | M | **Later**, with surge |
| 30 | **Surge forecast**, NTSLF or the Met Office | What surge is coming? | UK coast | Terms not found [U] | Not known | The Flood Guidance Statement already uses it | M | **No**, unless the forecasting centre offers it |
| 19 | **National River Flow Archive**, [UKCEH](https://nrfa.ceh.ac.uk/data/use-nrfa-data/nrfa-api) | Is this the highest flow on record? Hydrometrics | About 1,600 UK gauges [U]. Daily and peak flows, updated yearly [U] | Free, but **copies may be held for 30 days only**, no passing on [E] | API | The Hydrology API gives most of it under a freer licence | S | **No**. Use the Hydrology API |
| 21 | **CAMELS-GB v2**, [UKCEH](https://essd.copernicus.org/articles/18/4345/2026/) | What kind of catchment is this? The pilot | 671 catchments, daily 1970 to 2022, some hourly [E] | OGL, version not stated [E] | Files, a few GB | Checks job 46's outlines and gives descriptors. Not every gauge | S | **Worth a trial**, for the pilot |

## Past floods and warnings

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 2 | **Recorded Flood Outlines**, EA [Defra platform](https://environment.data.gov.uk/dataset/8c75e700-d465-11e4-8b5b-f0def148f590) | Has this area flooded before, when, and from what? Target Area, briefings | England. Revised 8 December 2026, quarterly [O] | OGL, attribution given on the page [O] | GIS file, under 1 GB | Nothing. **No outline does not mean no flood** | S | **Import now** |
| 29 | **Historic Flood Map**, EA [Defra platform](https://environment.data.gov.uk/dataset/889885c0-d465-11e4-9507-f0def148f590) | The same, as one merged shape | England, from 1946, quarterly [O] | OGL [O] | GIS file | The outlines above, with the dates taken off | S | **No**. Take the outlines |
| 31 | **Historic Flood Warnings**, EA | When was each warning issued in past years? | England [U]. Listed beside the map above [O] | OGL [U] | File | Overlaps `ea_warning_messages_history`. A check on it | S | **Later**, as a check |

## Defences, reservoirs, drainage and assets

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 6 | **Flood defences (AIMS)**, EA [Defra platform](https://environment.data.gov.uk/dataset/8e5be50f-d465-11e4-ba9a-f0def148f590) | Is there a wall or bank here, and to what standard? Target Area | England, assets the EA owns, manages or inspects. Not all others [E] | No public access limits [E]. OGL [U] | GIS file, about 1 GB | Nothing. A design standard is not a promise about tonight | S | **Import now**, after the five |
| 8 | **Reservoir flood extents**, EA [wet day](https://environment.data.gov.uk/dataset/d81646cf-37e5-4e71-bbcf-b7d5b9ca3a1c) | Who is below this dam? Target Area, Sites at risk | England, large raised reservoirs. Those commissioned after October 2016 are left out [E] | OGL, quarterly [E] | GIS file, about 1 GB | Nothing. Worst case, with no likelihood. Easily misread, so word it with care | S | **Worth a trial**, with a specialist's wording |
| 33 | **Sewers and drainage**, water companies | Can the drains cope? | By company | Not open [U] | Not available | Nothing | L | **No** |

## Land

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 23 | **LIDAR ground height, 1 m**, EA | How deep would water be at this door? | England, nearly all [U] | OGL [U] | Tiles, hundreds of GB at 1 m | The pilot uses its flow lines already. Depth needs a flood level as well | L | **Later** |
| 25 | **Land cover**, [UKCEH](https://www.ceh.ac.uk/data/ukceh-land-cover-maps) | How much of this catchment is town? The pilot | Great Britain, 10 m and 25 m, yearly [E] | Licence fee for business use. £300 administration for non-commercial [E] | GeoTIFF, a few GB | CAMELS-GB gives it per catchment for nothing | S | **No** |
| 27 | **OS Open Rivers**, Ordnance Survey | Which river is this, and what joins it? | Great Britain [U] | OGL [U] | One file | The EA flow lines in job 46 are finer | S | **Later** |
| 34 | **Soil and rock type**, BGS and Cranfield | How fast does rain run off? | Great Britain | Mostly paid [U] | GIS | Needs a model to use it | L | **No** |

## People, homes and vulnerability

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 12 | **AddressBase Premium or OS NGD**, [Ordnance Survey](https://docs.os.uk/more-than-maps/using-addressing/which-address-product-should-i-use) | Which addresses are homes? Every people count | Great Britain | Public sector agreement, access request pending | Platform table | The even spread over all addresses. See [SIMPLIFY.md](SIMPLIFY.md#4-addressbase-premium) | M | **Later**, when access comes |
| 17 | **More Census 2021 tables**, ONS | Who has no car, or little English? Target Area | England, by output area | OGL, from job 29 | Same route as job 29. Small | Adds two columns. 2021 is ageing | S | **Worth a trial** |
| 26 | **NaFRA2 with climate change**, EA | How does the risk grow by mid-century? | England [U] | OGL [U] | As job 30 | Sits beside today's bands. No use in an incident | M | **Later** |
| 35 | **Mobile phone population** | Who is here today? | UK | Paid, sensitive [U] | Supplier | Census residents | L | **No** |

## Critical sites and services

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | **Care directory**, [Care Quality Commission](https://www.cqc.org.uk) | Which care homes are under this warning? Sites at risk | England. Dated CSV files, about monthly or more often [E]. Address, postcode and service type [E] | **Licence not found** [U]. Files are public | One CSV, a few MB. Placed by postcode, as job 31 does | OpenStreetMap care homes. A postcode is not a front door | S | **Import now**, after the licence check |
| 16 | **Roads, bridges, caravan parks** from OpenStreetMap | Which way out floods first? Which parks are in the band? | UK | Open Database Licence | Already on the platform | Nothing. Patchy | M | **Worth a trial**, caravan parks first |
| 36 | **COMAH sites**, [HSE](https://www.hse.gov.uk/comah/comah-establishments.htm) | Is there a major chemical site here? | Great Britain. A search page, no national file found [E] | OGL for the site in general [E] | No bulk route found | Nothing. Gathering it by scraping would be wrong | L | **No**. Ask HSE for a list |

## Transport

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 37 | **Road and lane closures**, [National Highways](https://developer.data.nationalhighways.co.uk/) | Is the motorway shut by flooding? Overview | England's motorways and main roads. Planned, and unplanned since 2025 where signs show it [E] | Own licence based on OGL, free, sign-up, 10 calls a minute [E] | API, DATEX II. Small | Nothing. **Local roads, which flood most, are not in it** | M | **Later** |

## What is happening now

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 38 | **Live power cuts**, network operators, such as [National Grid](https://connecteddata.nationalgrid.co.uk/dataset/live-power-cuts) | Who is without power as well as flooded? | One feed per operator. Two found, near live [E] | A licence each. One feed's terms unknown [E] | Several APIs. Small | Nothing. Six sources, six shapes, holes between | L | **Later**. Look first for a joined feed |
| 39 | **National Storm Overflow Hub**, [water companies](https://www.streamwaterdata.co.uk/pages/the-national-storm-overflow-hub) | Are the sewers full? | England, within an hour [E] | CC BY 4.0 on one company's page. Check each [E] | API | Nothing. Unaudited [E]. A spill says the sewer is full, not that a street is | M | **Later** |
| 11 | **Satellite flood extent (GFM)**, [Copernicus](https://global-flood.emergency.copernicus.eu/technical-information/glofas-gfm/) | Where is the water, after the peak? Event replay | World, 20 m, aim of 8 hours after the picture [E]. A pass every few days at best | Terms not found [U]. Login needed [E] | API: [U] | Nothing. **Misses towns, trees and short floods**. Often late | M | **Worth a trial**, for review after an event |
| 40 | **Public reports**, social media | What do people see? | Anywhere | Personal data, unstable terms | | Nothing. False reports in an incident | L | **No** |

## Future climate

| Rank | Dataset and publisher | What it would answer, and for which product | Coverage, detail, record, delay | Licence, cost, sign-up | How read, size | Replaces, and main weakness | Effort | Verdict |
|---|---|---|---|---|---|---|---|---|
| 41 | **UKCP18 local projections**, Met Office [CEDA](https://catalogue.ceda.ac.uk/uuid/d5822183143c4011a2bb304ee7c0baf7/) | How much heavier will storms be? | UK, 2.2 km and 5 km, hourly, 1980 to 2080 [E] | OGL [E] | NetCDF, very large | Nothing. The Met Office advises **against** the 2.2 km hourly rain for decisions, and accepts the 5 km [E] | L | **No** for this pipeline. It answers a planning question |

## Checks still to make

These need someone who can open the pages, or a session with these sites allowed: `cqc.org.uk`, `datahub.metoffice.gov.uk`, `metoffice.gov.uk`, `registry.opendata.aws`, `ceh.ac.uk`, `bgs.ac.uk`, `os.uk`, `gov.uk`, `digital.nhs.uk`, `docs.databricks.com`, `cds.climate.copernicus.eu`, `land.copernicus.eu`, `developer.data.nationalhighways.co.uk`, `streamwaterdata.co.uk`.

The three that matter first are the CQC licence, the Met Office warnings terms, and the COSMOS-UK API terms.

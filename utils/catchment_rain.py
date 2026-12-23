# =============================================================================
# utils/catchment_rain.py
# The rain that fell on each catchment, hour by hour, from the rain gauges, with the radar where they have not reported. Plain functions with no Spark, so the
# tests can run them.
# Job 48 calls them.
#
#   hourly_gauges       quarter-hour gauge readings as hourly totals
#   hourly_radar        quarter-hour radar pictures as hourly totals
#   correction          how far to scale the radar towards the gauges, cell by cell
#   nearest_gauges      each catchment's rain from the gauges alone
#   blocks              the 6-hour blocks a period touches
#   rain_for_block      all of it for one block
#   maps_for_block      the same on the grid of utils/rain_maps.py
#
# WHY THE GAUGES COME FIRST   Each Cumbrian gauge was hidden in turn and its daily rain worked out from the others, for 23 to 24 October and 1 to 3 June 2026
#            (99 gauges, typically 7 km apart). The mean error in mm, October and June:
#              gauges alone 4.6 and 4.1     radar scaled to the gauges 6.7 and 5.9     radar alone 7.8 and 6.6
#            Letting the radar shape the rain between gauges made no real difference at a light touch and was worse at a heavy one. This may not hold where gauges
#            are further apart, or for one storm that falls between them, so the radar figure is kept beside the main one. Try it again before using this elsewhere.
# HOURS      An hour is named by its END, UTC: 13:00 is the rain from 12:00 to 13:00. Gauge readings and radar pictures are stamped the same way.
# LIMITS     An estimate, not a measurement. A catchment with few gauges, or with high ground above them all, can have had more rain than it says.
# =============================================================================

from datetime import timedelta

import numpy as np
import pandas as pd

from utils import rain_maps

RULE = dict(block_h=6,             # the correction is worked out over 6 hours, starting at 00, 06, 12 and 18 UTC
            max_quarter_mm=25.0,   # a quarter-hour reading above this is taken as a fault
            cap=100.0,             # mm/h: a higher radar rate counts as this
            min_pictures=3,        # an hour with fewer radar pictures than this has no radar rain
            wet_mm=2.0,            # a gauge is used when it and the radar over it add up to more than this
            min_gauges=5,          # with fewer wet gauges the radar is left as it is
            spread_km=8.0,         # how far one gauge's correction reaches
            prior=0.3,             # the pull towards the middle correction where no gauge is near
            odd=1.4,               # a gauge whose correction is further than this (natural log) from the middle one is left out
            nearest=5,             # gauges used for each cell
            near_km=12.0)          # the gauges give the main figure where one that reported is within this, on average over the catchment


def hourly_gauges(readings):
    """readings: gauge, date_time, value (mm in 15 minutes). A frame of hourly mm, hours down and gauges across. An hour needs all four readings."""
    r = readings.copy()
    r["value"] = pd.to_numeric(r["value"], errors="coerce")
    r = r[(r["value"] >= 0) & (r["value"] <= RULE["max_quarter_mm"])].drop_duplicates(["gauge", "date_time"])
    if r.empty:
        return pd.DataFrame()
    wide = r.pivot(index="date_time", columns="gauge", values="value")
    wide.index = pd.to_datetime(wide.index)
    return wide.resample("1h", closed="right", label="right").sum(min_count=4)


def hourly_radar(pictures, hour):
    """pictures: {time: mm/h in each cell, NaN for no data}. (mm in the hour ending `hour`, pictures used), with None for the mm where there are too few."""
    use = [pictures[t] for t in (hour - timedelta(minutes=m) for m in (45, 30, 15, 0)) if t in pictures]
    if len(use) < RULE["min_pictures"]:
        return None, len(use)
    stack = np.minimum(np.stack(use).astype(float), RULE["cap"])
    have = np.isfinite(stack)
    n = have.sum(0)
    return np.where(n >= RULE["min_pictures"], np.where(have, stack, 0).sum(0) / np.maximum(n, 1), np.nan), len(use)


def correction(gauge_mm, radar_mm, gauge_xy, cell_xy):
    """
    (factor for each cell, gauges used). gauge_mm and radar_mm are the block's totals at each gauge, the radar as the mean of the 3 by 3 km around it.
    The factor is 1 everywhere, with 0 gauges, when too few gauges are wet.
    """
    g, r = np.asarray(gauge_mm, float), np.asarray(radar_mm, float)
    ok = np.isfinite(g) & np.isfinite(r)
    ok[ok] = g[ok] + r[ok] > RULE["wet_mm"]
    one = np.ones(len(cell_xy))
    if ok.sum() < RULE["min_gauges"]:
        return one, 0
    log = np.log((g[ok] + 1) / (r[ok] + 1))
    xy, middle = np.asarray(gauge_xy, float)[ok], np.median(log)
    keep = np.abs(log - middle) < RULE["odd"]
    if keep.sum() < RULE["min_gauges"]:
        return one, 0
    log, xy = log[keep], xy[keep]
    d2 = ((np.asarray(cell_xy, float)[:, None, :] - xy[None, :, :]) ** 2).sum(2)
    w = np.exp(-d2 / (2 * RULE["spread_km"] ** 2))
    return np.exp((w @ log + RULE["prior"] * middle) / (w.sum(1) + RULE["prior"])), int(keep.sum())


def nearest_gauges(gauge_mm, gauge_xy, cell_xy):
    """(mm in each cell from the nearest gauges that have a reading, the nearest counting most; km to the nearest one). All NaN with no reading at all."""
    g = np.asarray(gauge_mm, float)
    ok = np.isfinite(g)
    if not ok.any():
        return np.full(len(cell_xy), np.nan), np.full(len(cell_xy), np.nan)
    d = np.sqrt(((np.asarray(cell_xy, float)[:, None, :] - np.asarray(gauge_xy, float)[ok][None, :, :]) ** 2).sum(2)) + 0.5
    near = np.argsort(d, 1)[:, :RULE["nearest"]]
    w = 1 / np.take_along_axis(d, near, 1) ** 2
    return (w * g[ok][near]).sum(1) / w.sum(1), d.min(1) - 0.5


def blocks(start, end):
    """[(first hour, last hour)] of every 6-hour block that holds an hour ending after `start` and by `end`. Hours by their end, so a block is 01:00 to 06:00."""
    size = timedelta(hours=RULE["block_h"])
    first = start.replace(hour=start.hour // RULE["block_h"] * RULE["block_h"], minute=0, second=0, microsecond=0)
    out = []
    while first < end:
        out.append((first + timedelta(hours=1), first + size))
        first += size
    return out


def _block(hours, pictures, gauges, gauge_xy, cell_xy, around):
    """(radar mm and pictures used by hour, the gauges' hourly table and places, the radar's factor in each of cell_xy, wet gauges behind it)."""
    radar, used = {}, {}
    for h in hours:
        radar[h], used[h] = hourly_radar(pictures, h)
    names = [g for g in gauges.columns if g in gauge_xy] if len(gauges) else []
    xy = np.array([gauge_xy[g] for g in names], float).reshape(-1, 2)
    table = gauges.reindex(hours)[names] if names else pd.DataFrame(index=hours)
    # Gauges report later than the radar, so an hour only counts towards the correction once enough of them are in
    both = [h for h in hours if radar[h] is not None and table.loc[h].notna().sum() >= RULE["min_gauges"]]
    factor, wet = np.ones(len(cell_xy)), 0
    if both and names:
        total = np.sum([radar[h] for h in both], axis=0)
        at_gauge = np.array([total[around[g]].mean() if g in around else np.nan for g in names])      # NaN where any of the nine cells has none
        factor, wet = correction(table.loc[both].sum(min_count=len(both)).to_numpy(), at_gauge, xy, cell_xy)
    return radar, used, table, xy, factor, wet


def rain_for_block(hours, pictures, gauges, gauge_xy, weights, cell_xy, around):
    """
    One dict per catchment and hour that has any rain figure.

    hours     the hours of the block that have ended
    pictures  {time: mm/h in the cells below}, for the block
    gauges    hourly_gauges, for the block
    gauge_xy  {gauge: (km east, km north)}
    weights   a catchments.Weights on the radar grid
    cell_xy   the middle of each of weights.cells, in km
    around    {gauge: the places in a picture of the 3 by 3 cells around it}. A picture holds weights.cells first, then any others these need.
    """
    n = len(weights.cells)
    radar, used, table, xy, factor, wet = _block(hours, pictures, gauges, gauge_xy, cell_xy, around)
    rows, nothing = [], np.full(len(weights.codes), np.nan)
    for h in hours:
        readings = table.loc[h].to_numpy(float)
        from_gauges, km = (weights.mean(v) for v in nearest_gauges(readings, xy, cell_xy)) if len(readings) else (nothing, nothing)
        from_radar = weights.mean(radar[h][:n]) if radar[h] is not None else nothing
        scaled = weights.mean(radar[h][:n] * factor) if radar[h] is not None else nothing
        for i, code in enumerate(weights.codes):
            if km[i] <= RULE["near_km"] or not np.isfinite(scaled[i]):
                mm, by = from_gauges[i], "gauges"
            else:
                mm, by = scaled[i], "radar scaled to gauges" if wet else "radar"
            if np.isfinite(mm):
                some = lambda v, d=3: round(float(v), d) if np.isfinite(v) else None
                rows.append({"station_reference": code, "hour_end": h, "rain_mm": some(mm), "method": by, "radar_mm": some(from_radar[i]), "gauge_mm": some(from_gauges[i]),
                             "nearest_gauge_km": some(km[i], 1), "gauges_reporting": int(np.isfinite(readings).sum()), "radar_pictures": used[h]})
    return rows


def maps_for_block(hours, pictures, gauges, gauge_xy, map_xy, radar_at, around):
    """
    [(hour, mm in each cell of the map, gauges reporting, radar pictures used)] for the hours with any figure. The arguments are those of rain_for_block, and:

    map_xy    the middle of each cell of the map, in km
    radar_at  one row per cell of the map: the places in a picture of the radar cells inside it
    """
    radar, used, table, xy, factor, _ = _block(hours, pictures, gauges, gauge_xy, map_xy, around)
    out = []
    for h in hours:
        readings = table.loc[h].to_numpy(float)
        mm, km = nearest_gauges(readings, xy, map_xy)
        scaled = radar[h][radar_at].mean(1) * factor if radar[h] is not None else None
        v = rain_maps.blend(mm, km, scaled)
        if np.isfinite(v).any():
            out.append((h, v, int(np.isfinite(readings).sum()), used[h]))
    return out

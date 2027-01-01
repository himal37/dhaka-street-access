"""Three questions taken from recent research on walking access.

1. Is a low score a gap in the city or a gap in the map?  Compare two independent maps.
2. What does each metro station reach?                    Use several walking distances.
3. Who is left out if everyone is given the same speed?   Use a shorter walk for older residents.
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from access import Network, xy
from analysis import load, share
from config import DB, EVERYDAY, LIMIT_M, RESULTS

CONFIDENCE = 0.6
OLDER_M = 700   # what older adults covered in 15 minutes in Shanghai (Dong et al., 2026); a scenario, not a Dhaka measurement
UN_METRO_M = 1000  # distance to metro used in UN indicator 11.2.1
WALKS = {"700 m": OLDER_M, "1,000 m": UN_METRO_M, "1,200 m": LIMIT_M}


def second_map(L, net, snapped):
    """Walks to the nearest service on OpenStreetMap, on Overture, and on either of them."""
    places = gpd.read_file(DB, layer="places_overture")
    osm = L["walk_m"][EVERYDAY]

    def walks(cut):
        good = places[places["confidence"] >= cut]
        return pd.DataFrame({s: net.nearest(snapped, xy(good[good["service"] == s])) for s in EVERYDAY})
    by_cut = {cut: walks(cut) for cut in (0.4, CONFIDENCE, 0.8)}
    return places, osm, by_cut[CONFIDENCE], {cut: np.minimum(osm, w) for cut, w in by_cut.items()}


def by_map(osm, over, both, people):
    rows = [{"service": s, "openstreetmap": share(osm[s] <= LIMIT_M, people), "overture": share(over[s] <= LIMIT_M, people),
             "either": share(both[CONFIDENCE][s] <= LIMIT_M, people)} for s in EVERYDAY]
    five = [d.max(axis=1) <= LIMIT_M for d in (osm, over, both[CONFIDENCE])]
    rows.append({"service": "All five", **dict(zip(("openstreetmap", "overture", "either"), (share(f, people) for f in five)))})
    return pd.DataFrame(rows)


def thanas(L, places, osm, over, both):
    h, rows = L["homes"], []
    good = places[places["confidence"] >= CONFIDENCE]
    five = {"openstreetmap": osm, "overture": over, "either": both[CONFIDENCE], "either_loose": both[0.4], "either_strict": both[0.8]}
    five = {k: d.max(axis=1) <= LIMIT_M for k, d in five.items()}
    for a, i in h.groupby("area").groups.items():
        p = h.loc[i, "people"]
        rows.append({"area": a, "people": p.sum(), **{k: share(v.loc[i], p) for k, v in five.items()},
                     "worst_service": max(EVERYDAY, key=lambda s: share(both[CONFIDENCE].loc[i, s] > LIMIT_M, p))})
    d = pd.DataFrame(rows).merge(L["areas"][["area", "area_id", "city"]])
    d["osm_places"] = d["area_id"].map(L["services"][L["services"]["service"].isin(EVERYDAY)].groupby("area_id").size()).fillna(0)
    d["overture_places"] = d["area_id"].map(good.groupby("area_id").size()).fillna(0)

    def verdict(r):
        if r["openstreetmap"] >= 0.7:
            return "well served on OpenStreetMap"
        if r["either_strict"] >= 0.7:
            return "mostly a map gap"
        return "still low on both maps" if r["either_loose"] < 0.7 else "unclear"
    d["reading"] = d.apply(verdict, axis=1)
    return d.sort_values("either").drop(columns="area_id")


def stations(L, net, snapped):
    """Residents within reach of each station. Catchments overlap, so the rows add up to more than the total."""
    h, s = L["homes"], L["services"].query("service == 'Metro station'").sort_values("name_en")
    older = h["people"] * h["area_id"].map(L["areas"].set_index("area_id")["older_share"])
    rows, walk_all, line_all = [], [], []
    for p in s.itertuples():
        point = np.array([[p.geometry.x, p.geometry.y]])
        walk, line = net.nearest(snapped, point), cKDTree(point).query(xy(h))[0]
        walk_all.append(walk)
        line_all.append(line)
        rows.append({"station": p.name_en.replace("Sarawni", "Sarani"), "north": p.geometry.y, **{f"walk {k}": h["people"][walk <= m].sum() for k, m in WALKS.items()},
                     **{f"circle {k}": h["people"][line <= m].sum() for k, m in WALKS.items()}, "older within 700 m": older[walk <= OLDER_M].sum()})
    walk, line = np.min(walk_all, axis=0), np.min(line_all, axis=0)
    rows.append({"station": "All stations, each person once", "north": -1, **{f"walk {k}": h["people"][walk <= m].sum() for k, m in WALKS.items()},
                 **{f"circle {k}": h["people"][line <= m].sum() for k, m in WALKS.items()}, "older within 700 m": older[walk <= OLDER_M].sum()})
    d = pd.DataFrame(rows).sort_values("north", ascending=False).drop(columns="north")
    d["real share of circle, 1,200 m"] = d["walk 1,200 m"] / d["circle 1,200 m"]
    return d


def older_residents(L, both):
    h = L["homes"]
    older = h["people"] * h["area_id"].map(L["areas"].set_index("area_id")["older_share"])
    walk = both[CONFIDENCE].assign(**{"Metro station": L["walk_m"]["Metro station"]})
    walk["All five"] = both[CONFIDENCE].max(axis=1)
    rows = [{"service": s, "all residents, 1,200 m": share(walk[s] <= LIMIT_M, h["people"]),
             "older residents, 1,200 m": share(walk[s] <= LIMIT_M, older), "older residents, 700 m": share(walk[s] <= OLDER_M, older)} for s in walk]
    return pd.DataFrame(rows), float(older.sum())


def main():
    L = load()
    net, people = Network(L["streets"]), L["homes"]["people"]
    snapped = net.snap(xy(L["homes"]))
    places, osm, over, both = second_map(L, net, snapped)
    maps, thana, metro = by_map(osm, over, both, people), thanas(L, places, osm, over, both), stations(L, net, snapped)
    old, count = older_residents(L, both)
    for name, d in {"two_maps": maps, "two_maps_by_thana": thana, "metro_stations": metro, "older_residents": old}.items():
        d.to_csv(RESULTS / f"{name}.csv", index=False, float_format="%.4f")
    cuts = {str(c): round(share(b.max(axis=1) <= LIMIT_M, people), 4) for c, b in both.items()}
    summary = {"older_residents": round(count), "all_five_on_either_map_by_confidence": cuts,
               "thanas_by_reading": thana.groupby("reading")["people"].agg(["size", "sum"]).round().to_dict("index")}
    (RESULTS / "trends_summary.json").write_text(json.dumps(summary, indent=1))
    pd.set_option("display.width", 250, "display.max_columns", 40)
    for d in (maps, thana, metro, old):
        print(d.round(3).to_string(index=False), "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

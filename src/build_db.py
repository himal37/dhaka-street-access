"""Turn the raw downloads into one spatial database, data/dhaka_access.gpkg.

A GeoPackage is a SQLite file, so it opens in QGIS and also answers plain SQL.
"""
import sqlite3

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import rasterio
from rasterio.windows import from_bounds

from config import (CENSUS_2022, DB, EDGE_M, FOOD_SHOPS, HEALTH, NOT_WALKABLE, RAW, RESULTS, UTM)


def study_areas():
    """2011 thanas, cut to today's two city corporations."""
    cities = gpd.read_file(RAW / "bgd_admin3.geojson", where="adm3_name LIKE 'Dhaka%City Corporation'")
    cities = cities.to_crs(UTM)[["adm3_name", "geometry"]]
    cities["city"] = cities.pop("adm3_name").str.replace(" City Corporation", "")
    thanas = gpd.read_file(RAW / "Bangladesh.gdb", layer="BD_GEOG_ADM3_2011_uscb_202107",
                           where="ADM2_NAME IN ('DHAKA','GAZIPUR','NARAYANGANJ')").to_crs(UTM)
    names = {"New Marketthana": "New Market", "Sabujbaghthana": "Sabujbagh", "Sher-E-Bangla Nagar": "Sher-e-Bangla Nagar"}
    thanas["area"] = thanas["ADM3_NAME"].str.title().replace(names)
    whole = thanas.set_index("area").area
    parts = gpd.overlay(thanas[["area", "geometry"]], cities, keep_geom_type=True)
    parts["km2"] = parts.area / 1e6
    # The two boundary sources do not line up exactly, so ignore slivers along the edges.
    parts = parts[(parts["km2"] > 0.2 * parts["area"].map(whole) / 1e6)]
    main_city = parts.sort_values("km2").groupby("area")["city"].last()
    areas = parts.dissolve("area", aggfunc={"km2": "sum"}).reset_index()
    areas["city"] = areas["area"].map(main_city)
    # Thana estimates for 2022 add up to more than the census counted, so use only how they split each city.
    table = pd.read_csv(RAW / "bgd_admpop_adm3_2022.csv").query("ADM2_NAME == 'Dhaka'")
    areas["estimate"] = areas["area"].str.lower().map(table.set_index(table["ADM3_NAME"].str.lower())["T_TL"])
    assert areas["estimate"].notna().all()
    ages = [f"T_{a}" for a in ("60_64", "65_69", "70_74", "75_79", "80Plus")]
    older = (table[ages].sum(axis=1) / table["T_TL"]).set_axis(table["ADM3_NAME"].str.lower())
    areas["older_share"] = areas["area"].str.lower().map(older)  # residents aged 60 or over
    areas["people"] = areas["estimate"] / areas.groupby("city")["estimate"].transform("sum") * areas["city"].map(CENSUS_2022)
    areas.insert(0, "area_id", range(1, len(areas) + 1))
    return areas


def street_graph(zone):
    """Walkable streets as an OSMnx graph. Two streets join only where they share a mapped point,
    so a flyover does not connect to the road below it."""
    box = tuple(gpd.GeoSeries([zone], crs=UTM).to_crs(4326).total_bounds)
    ways = gpd.read_file(RAW / "roads.gpkg", bbox=box)
    ways = ways[(ways.geom_type == "LineString") & ~ways["highway"].isin(NOT_WALKABLE)]
    ways = ways[ways.to_crs(UTM).intersects(zone)]
    lonlat = [np.round(np.asarray(g.coords)[:, :2], 7) for g in ways.geometry]
    ids, points = pd.factorize(pd.MultiIndex.from_arrays(np.vstack(lonlat).T))
    xy = gpd.GeoSeries(gpd.points_from_xy(points.get_level_values(0), points.get_level_values(1)), crs=4326).to_crs(UTM)
    G = nx.MultiDiGraph(crs=UTM, simplified=False)
    G.add_nodes_from((i, {"x": p.x, "y": p.y}) for i, p in enumerate(xy))
    X, Y, start = xy.x.to_numpy(), xy.y.to_numpy(), 0
    for coords, osmid, kind in zip(lonlat, ways["id"], ways["highway"]):
        n = ids[start:start + len(coords)]
        start += len(coords)
        for u, v in zip(n[:-1], n[1:]):
            if u != v:
                data = {"osmid": osmid, "highway": kind, "length": float(np.hypot(X[u] - X[v], Y[u] - Y[v]))}
                G.add_edge(u, v, **data)
                G.add_edge(v, u, **data)
    total = sum(d["length"] for *_, d in G.edges(data=True))
    G = ox.truncate.largest_component(G)
    kept = sum(d["length"] for *_, d in G.edges(data=True)) / total
    return ox.convert.to_undirected(ox.simplify_graph(G)), kept


def services(zone):
    box = tuple(gpd.GeoSeries([zone], crs=UTM).to_crs(4326).total_bounds)
    poi = gpd.read_file(RAW / "points_of_interest.gpkg", bbox=box).to_crs(UTM)
    rail = gpd.read_file(RAW / "railways.gpkg", bbox=box).to_crs(UTM)
    health = gpd.read_file(RAW / "health_facilities.gpkg", bbox=box).to_crs(UTM)
    school = gpd.read_file(RAW / "education_facilities.gpkg", bbox=box).to_crs(UTM)
    metro_names = ["Uttara North", "Uttara Center", "Uttara South", "Pallabi", "Mirpur 11", "Mirpur 10", "Kazipara",
                   "Shewrapara", "Agargaon", "Bijoy Sarawni", "Farmgate", "Karwan Bazar", "Shahbagh",
                   "Dhaka University", "Bangladesh Secretariat", "Motijheel"]
    parts = {
        "School": school[school["amenity"].isin(["school", "kindergarten"])],
        "Healthcare": health[health["amenity"].isin(HEALTH)],
        "Pharmacy": health[health["amenity"] == "pharmacy"],
        "Food market": poi[(poi["amenity"] == "marketplace") | poi["shop"].isin(FOOD_SHOPS)],
        "Bank or ATM": poi[poi["amenity"].isin(["bank", "atm"])],
        "Metro station": rail[(rail["railway"] == "station") & rail["name_en"].isin(metro_names)
                              & (rail.geom_type == "Point")],
    }
    out = []
    for kind, d in parts.items():
        d = gpd.GeoDataFrame({"service": kind, "osm_id": d["id"], "name": d["name"], "name_en": d["name_en"]},
                             geometry=d.representative_point(), crs=UTM)
        # The same place is sometimes mapped twice, as a point and as a building.
        cell = (d.geometry.x // 75).astype(int).astype(str) + "_" + (d.geometry.y // 75).astype(int).astype(str)
        twin = d["name"].notna() & d.assign(cell=cell).duplicated(["name", "cell"])
        out.append(d[~twin & d.within(zone)])
    out = pd.concat(out, ignore_index=True)
    out.insert(0, "service_id", range(1, len(out) + 1))
    return out


def homes(areas):
    """Meta's 30 m population grid added up to blocks of about 90 m, then scaled to the thana totals.
    The grid says where in a thana people live; the totals say how many."""
    box = areas.to_crs(4326).total_bounds
    with rasterio.open(RAW / "bgd_general_2020.tif") as src:
        w = from_bounds(*box, src.transform).round_offsets().round_lengths()
        people = np.nan_to_num(src.read(1, window=w).astype(float))
        t = src.window_transform(w)
    people[people < 0] = 0
    r, c = np.nonzero(people)
    d = pd.DataFrame({"people": people[r, c], "lon": t.c + (c + 0.5) * t.a, "lat": t.f + (r + 0.5) * t.e,
                      "r": r // 3, "c": c // 3})
    d["lon"], d["lat"] = d["lon"] * d["people"], d["lat"] * d["people"]
    d = d.groupby(["r", "c"], as_index=False)[["people", "lon", "lat"]].sum()
    g = gpd.GeoDataFrame({"people": d["people"]}, crs=4326,
                         geometry=gpd.points_from_xy(d["lon"] / d["people"], d["lat"] / d["people"])).to_crs(UTM)
    g = g.sjoin(areas[["area_id", "geometry"]], predicate="within").drop(columns="index_right")
    g["people_grid"] = g["people"]
    g["people"] *= g["area_id"].map(areas.set_index("area_id")["people"] / g.groupby("area_id")["people"].sum())
    g.insert(0, "home_id", range(1, len(g) + 1))
    return g


def main():
    areas = study_areas()
    zone = areas.union_all().buffer(EDGE_M)
    G, kept = street_graph(zone)
    nodes, streets = ox.graph_to_gdfs(G)
    nodes = nodes.reset_index(names="node_id")[["node_id", "geometry"]]
    streets = streets.reset_index()
    streets["highway"] = streets["highway"].map(lambda h: h if isinstance(h, str) else h[0])
    streets = streets[["u", "v", "highway", "length", "geometry"]]
    streets.insert(0, "street_id", range(1, len(streets) + 1))
    ends = pd.concat([streets["u"], streets["v"]]).value_counts()
    nodes["streets"] = nodes["node_id"].map(ends)
    inside = areas[["area_id", "geometry"]]
    place, people = services(zone), homes(areas)

    def locate(d):
        hit = d.sjoin(inside, how="left", predicate="within")
        return hit[~hit.index.duplicated()]["area_id"].astype("Int64")

    nodes["area_id"], place["area_id"] = locate(nodes), locate(place)
    mid = gpd.GeoDataFrame(geometry=streets.interpolate(0.5, normalized=True), crs=UTM)
    streets["area_id"] = locate(mid)
    DB.unlink(missing_ok=True)
    layers = {"areas": areas, "nodes": nodes, "streets": streets, "services": place, "homes": people}
    for name, d in layers.items():
        d.to_file(DB, layer=name, driver="GPKG", promote_to_multi=(name == "areas"))
    with sqlite3.connect(DB) as con:
        for table, column in [("nodes", "area_id"), ("streets", "area_id"), ("services", "service"), ("homes", "area_id")]:
            con.execute(f"CREATE INDEX idx_{table}_{column} ON {table}({column})")
    print({k: len(v) for k, v in layers.items()}, f"streets kept in the connected network: {kept:.1%}")
    print("people", round(people["people"].sum()), place["service"].value_counts().to_dict())
    pd.Series({"street_length_connected": round(kept, 4)}).to_json(RESULTS / "build.json")


if __name__ == "__main__":
    main()

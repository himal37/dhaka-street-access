"""Answer the project's questions from the database and save the tables in results/."""
import json
import sqlite3

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import statsmodels.formula.api as smf
from scipy.spatial import cKDTree

from access import Network, xy
from config import DB, EVERYDAY, LIMIT_M, RESULTS, SERVICES

rng = np.random.default_rng(1)


def load():
    layers = {x: gpd.read_file(DB, layer=x) for x in ("areas", "nodes", "streets", "services", "homes")}
    with sqlite3.connect(DB) as con:
        walks = pd.read_sql("SELECT * FROM walks", con)
    homes = layers["homes"].merge(layers["areas"][["area_id", "area", "city"]])
    for col in ("walk_m", "straight_m"):
        wide = walks.pivot(index="home_id", columns="service", values=col).loc[homes["home_id"]].reset_index(drop=True)
        layers[col] = wide[SERVICES]
    layers["homes"] = homes
    return layers


def share(mask, people):
    return float(np.average(mask, weights=people))


def weighted_median(x, w):
    order = np.argsort(x)
    return float(np.asarray(x)[order][np.searchsorted(np.cumsum(np.asarray(w)[order]), np.sum(w) / 2)])


def by_service(L, people):
    """Share of people within a 15 minute walk, against a circle of the same radius."""
    rows, areas = [], L["homes"]["area_id"].to_numpy()
    picks = [np.concatenate([np.flatnonzero(areas == a) for a in rng.choice(np.unique(areas), 41)]) for _ in range(500)]
    walk5, straight5 = L["walk_m"][EVERYDAY].max(axis=1), L["straight_m"][EVERYDAY].max(axis=1)
    for s in SERVICES + ["All five everyday services"]:
        w, c = (walk5, straight5) if s.startswith("All") else (L["walk_m"][s], L["straight_m"][s])
        w, c, p = w.to_numpy(), c.to_numpy(), people.to_numpy()
        boot = np.array([[share(w[i] <= LIMIT_M, p[i]), share(c[i] <= LIMIT_M, p[i]) - share(w[i] <= LIMIT_M, p[i])] for i in picks])
        lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
        rows.append({"service": s, "share_walk": share(w <= LIMIT_M, p), "walk_low": lo[0], "walk_high": hi[0],
                     "share_circle": share(c <= LIMIT_M, p), "overstated": share(c <= LIMIT_M, p) - share(w <= LIMIT_M, p),
                     "over_low": lo[1], "over_high": hi[1], "people_beyond": p[w > LIMIT_M].sum(),
                     "median_walk_min": weighted_median(w, p) / 80})
    return pd.DataFrame(rows)


def circle_radius(walk, straight, people, limit=LIMIT_M):
    """Radius of the circle that gives the same coverage as a real walk of this length."""
    radii, out = np.arange(300, limit + 1, 10), {}
    for s in walk:
        target = share(walk[s] <= limit, people)
        cover = np.array([share(straight[s] <= r, people) for r in radii])
        out[s] = int(radii[np.abs(cover - target).argmin()])
    return out


def detours(L, people):
    """Walk divided by straight line, for homes at least 200 m from the service."""
    out = {}
    for s in SERVICES:
        far = L["straight_m"][s] >= 200
        out[s] = weighted_median((L["walk_m"][s] / L["straight_m"][s])[far], people[far])
    return out


def street_shape(L):
    """Street pattern of each thana, with OSMnx for the direction measure."""
    rows = []
    for a in L["areas"].itertuples():
        n = L["nodes"].query("area_id == @a.area_id")
        s = L["streets"].query("area_id == @a.area_id")
        G = nx.MultiGraph(crs="EPSG:4326")  # only the bearings are used, and they are set by hand
        ends = np.array([(*g.coords[0][:2], *g.coords[-1][:2]) for g in s.geometry])
        bearing = np.degrees(np.arctan2(ends[:, 2] - ends[:, 0], ends[:, 3] - ends[:, 1])) % 360
        G.add_nodes_from(range(2 * len(s)))
        G.add_edges_from((2 * i, 2 * i + 1, {"bearing": b, "length": l}) for i, (b, l) in enumerate(zip(bearing, s["length"])))
        entropy = ox.bearing.orientation_entropy(G, weight="length")
        gap = np.hypot(ends[:, 0] - ends[:, 2], ends[:, 1] - ends[:, 3])
        flat, grid = np.log(36), np.log(4)
        rows.append({"area_id": a.area_id, "junctions_km2": (n["streets"] >= 3).sum() / a.km2,
                     "street_km_km2": s["length"].sum() / 1000 / a.km2, "dead_end_share": (n["streets"] == 1).mean(),
                     "street_length_m": s["length"].mean(), "bendiness": s["length"].sum() / gap.sum(),
                     "grid_order": 1 - ((entropy - grid) / (flat - grid)) ** 2})
    return pd.DataFrame(rows)


def by_area(L, people):
    h = L["homes"].assign(people=people)
    reach = (L["walk_m"] <= LIMIT_M).astype(float)
    reach["all_five"] = reach[EVERYDAY].min(axis=1)
    detour = (L["walk_m"][EVERYDAY] / L["straight_m"][EVERYDAY].clip(lower=50)).median(axis=1)
    rows = []
    for a, i in h.groupby("area_id").groups.items():
        p = h.loc[i, "people"]
        rows.append({"area_id": a, "people": p.sum(), **{k: share(reach.loc[i, k], p) for k in reach},
                     "detour": weighted_median(detour.loc[i], p),
                     "beyond_all_five": (p * (1 - reach.loc[i, "all_five"])).sum()})
    mapped = L["services"][L["services"]["service"].isin(EVERYDAY)].groupby("area_id").size()
    d = L["areas"][["area_id", "area", "city", "km2"]].merge(pd.DataFrame(rows)).merge(street_shape(L))
    d["people_km2"] = d["people"] / d["km2"]
    d["services_per_10k"] = d["area_id"].map(mapped) / d["people"] * 1e4
    return d.sort_values("all_five")


def location_or_streets(L):
    """log(walk) = log(straight line) + log(detour), so the variance of walking distance splits exactly in two."""
    rows, p = [], L["homes"]["people"]
    for s in SERVICES:
        straight = np.log(L["straight_m"][s].clip(lower=50))
        walk = np.log(np.maximum(L["walk_m"][s], L["straight_m"][s].clip(lower=50)))
        c = np.cov(np.vstack([walk, straight, walk - straight]), aweights=p)
        rows.append({"service": s, "from_location": c[0, 1] / c[0, 0], "from_streets": c[0, 2] / c[0, 0]})
    return pd.DataFrame(rows)


def squares(L, side=500):
    """Street pattern and detours in 500 m squares."""
    def key(x, y):
        return (np.asarray(x) // side).astype(int) * 100000 + (np.asarray(y) // side).astype(int)
    h, n, s = L["homes"], L["nodes"], L["streets"]
    detour = np.log(L["walk_m"][EVERYDAY].clip(lower=50) / L["straight_m"][EVERYDAY].clip(lower=50)).clip(lower=0).mean(axis=1)
    k = key(h.geometry.x, h.geometry.y)
    t = pd.DataFrame({"k": k, "p": h["people"], "wd": detour * h["people"], "area": h["area"],
                      "log_near": np.log(L["straight_m"][EVERYDAY].clip(lower=50)).mean(axis=1) * h["people"]})
    d = t.groupby("k").agg(people=("p", "sum"), wd=("wd", "sum"), near=("log_near", "sum"), area=("area", "first"))
    d["log_detour"], d["log_near"] = d["wd"] / d["people"], d["near"] / d["people"]
    nk = pd.Series(key(n.geometry.x, n.geometry.y))
    d["junctions"] = nk[(n["streets"] >= 3).to_numpy()].value_counts()
    d["dead_end_share"] = (n["streets"] == 1).groupby(nk.to_numpy()).mean()
    mid = s.interpolate(0.5, normalized=True)
    d["street_length"] = s["length"].groupby(key(mid.x, mid.y)).mean()
    d = d[(d["people"] >= 200) & (d["junctions"] >= 5)].dropna().reset_index()
    d["x"], d["y"] = d["k"] // 100000 * side, d["k"] % 100000 * side
    d["log_junctions"] = np.log(d["junctions"] / (side / 1000) ** 2)
    d["log_density"] = np.log(d["people"] / (side / 1000) ** 2)
    d["dead_ends_10pt"] = d["dead_end_share"] * 10
    return d


def morans_i(values, points, reach=750, tries=999):
    """Moran's I for neighbouring squares, with a p-value from shuffling."""
    pairs = cKDTree(points).query_pairs(reach, output_type="ndarray")
    a, b = np.r_[pairs[:, 0], pairs[:, 1]], np.r_[pairs[:, 1], pairs[:, 0]]
    z = np.asarray(values) - np.mean(values)

    def index(v):
        return len(v) / len(a) * (v[a] @ v[b]) / (v @ v)
    real = index(z)
    return real, (1 + sum(index(rng.permutation(z)) >= real for _ in range(tries))) / (tries + 1)


def regressions(d):
    plain = "log_detour ~ log_junctions + dead_ends_10pt + log_density + log_near"
    rows, notes = [], {}
    for name, formula in {"plain": plain, "within thanas": plain + " + C(area)"}.items():
        fit = smf.ols(formula, d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["area"])[0]})
        i, p = morans_i(fit.resid, d[["x", "y"]].to_numpy())
        notes[name] = {"r2": fit.rsquared, "squares": len(d), "moran_i": i, "moran_p": p}
        ci = fit.conf_int()
        rows += [{"model": name, "term": t, "estimate": fit.params[t], "low": ci.loc[t, 0], "high": ci.loc[t, 1],
                  "p": fit.pvalues[t]} for t in ("log_junctions", "dead_ends_10pt", "log_density", "log_near")]
    # Block bootstrap: redraw 2 km blocks, which keeps neighbouring squares together.
    blocks = [g for _, g in d.groupby([d["x"] // 2000, d["y"] // 2000])]
    boot = pd.DataFrame([smf.ols(plain, pd.concat([blocks[i] for i in rng.integers(len(blocks), size=len(blocks))])).fit().params
                         for _ in range(500)])
    for t in ("log_junctions", "dead_ends_10pt", "log_density", "log_near"):
        rows.append({"model": "plain, block bootstrap", "term": t, "estimate": boot[t].mean(),
                     "low": boot[t].quantile(0.025), "high": boot[t].quantile(0.975), "p": np.nan})
    return pd.DataFrame(rows), notes


def checks(L):
    """Repeat the main results with other assumptions and with missing map data."""
    h, base = L["homes"], L["homes"]["people"]
    net, W, C = Network(L["streets"]), L["walk_m"], L["straight_m"]
    snapped, here = net.snap(xy(h)), xy(h)
    pts = {s: xy(L["services"].query("service == @s")) for s in SERVICES}

    def row(name, walk=W, circle=C, people=base, limit=LIMIT_M):
        r = circle_radius(walk, circle, people, limit)
        return {"check": name, "metro_walk": share(walk["Metro station"] <= limit, people),
                "metro_circle": share(circle["Metro station"] <= limit, people),
                "all_five": share(walk[EVERYDAY].max(axis=1) <= limit, people),
                "all_five_circle": share(circle[EVERYDAY].max(axis=1) <= limit, people),
                "circle_share_of_walk": np.mean(list(r.values())) / limit}

    def routed(network, places, at=None):
        return pd.DataFrame({s: network.nearest(at or here, places[s]) for s in SERVICES})

    grid = h["people_grid"]
    core = ~h["area"].isin(["Uttar Khan", "Turag", "Badda", "Demra", "Khilkhet"])
    quiet = Network(L["streets"][~L["streets"]["highway"].isin(["trunk", "trunk_link", "primary_link"])])
    exits = W.assign(**{"Metro station": (W["Metro station"] - 100).clip(lower=0)})
    rows = [row("Main result"), row("Slower walk, 4 km/h", limit=1000), row("Faster walk, 5.5 km/h", limit=1375),
            row("People spread by the grid alone", people=grid),
            row("Without the five largest outer thanas", W[core], C[core], base[core]),
            row("Metro entrances 100 m nearer than the station point", exits),
            row("No walking along trunk roads", routed(quiet, pts))]
    for lost in (0.25, 0.5):
        out = []
        for _ in range(10):
            keep = {s: p if s == "Metro station" else p[rng.random(len(p)) > lost] for s, p in pts.items()}
            circle = pd.DataFrame({s: cKDTree(p).query(here)[0] for s, p in keep.items()})
            out.append(row("", routed(net, keep, snapped), circle))
        rows.append({"check": f"{lost:.0%} of everyday services removed at random", **pd.DataFrame(out).drop(columns="check").mean()})
    return pd.DataFrame(rows)


def main():
    L = load()
    people = L["homes"]["people"]
    service, area = by_service(L, people), by_area(L, people)
    split, sq, check = location_or_streets(L), squares(L), checks(L)
    fits, notes = regressions(sq)
    for name, d in {"access_by_service": service, "access_by_area": area, "location_or_streets": split,
                    "detour_regression": fits, "checks": check, "squares_500m": sq.drop(columns=["wd", "near", "k"])}.items():
        d.to_csv(RESULTS / f"{name}.csv", index=False, float_format="%.4f")
    small = area[["all_five", "services_per_10k", "junctions_km2", "people_km2", "detour"]].corr("spearman")["all_five"]
    summary = {"people": float(people.sum()), "junctions": int((L["nodes"]["streets"] >= 3).sum()),
               "street_km": float(L["streets"].loc[L["streets"]["area_id"].notna(), "length"].sum() / 1000),
               "circle_radius_m": circle_radius(L["walk_m"], L["straight_m"], people), "detour": detours(L, people), "models": notes, "spearman_with_all_five": small.round(3).to_dict()}
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=1))
    pd.set_option("display.width", 220, "display.max_columns", 40)
    for d in (service, area[["area", "people", "all_five", "Metro station", "services_per_10k", "detour"]], split, fits, check):
        print(d.round(3).to_string(), "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

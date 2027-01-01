"""Walk from every home to the nearest service of each kind, along the streets and in a straight line."""
import sqlite3

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from config import DB, SERVICES

STEP_M = 40  # long streets are cut into pieces this short, so homes join the street beside them


def xy(d):
    return np.column_stack([d.geometry.x, d.geometry.y])


class Network:
    """The street layer as a routing table."""

    def __init__(self, streets):
        points, pairs, lengths, node_at, n = [], [], [], {}, 0
        for u, v, g in zip(streets["u"], streets["v"], streets.geometry):
            c = np.asarray(g.segmentize(STEP_M).coords)[:, :2]
            ids = np.empty(len(c), int)
            for end, key in ((0, tuple(c[0].round(2))), (-1, tuple(c[-1].round(2)))):
                if key not in node_at:
                    node_at[key], n = n, n + 1
                    points.append(c[end][None])
                ids[end] = node_at[key]
            if len(c) > 2:
                ids[1:-1] = np.arange(n, n + len(c) - 2)
                n += len(c) - 2
                points.append(c[1:-1])
            pairs.append(np.column_stack([ids[:-1], ids[1:]]))
            lengths.append(np.hypot(*np.diff(c, axis=0).T))
        self.points, p, w = np.vstack(points), np.vstack(pairs), np.concatenate(lengths)
        keep = p[:, 0] != p[:, 1]
        table = pd.DataFrame({"a": p.min(1), "b": p.max(1), "w": w})[keep].groupby(["a", "b"], as_index=False)["w"].min()
        self.matrix = coo_matrix((table["w"], (table["a"], table["b"])), shape=(n, n)).tocsr()
        self.tree = cKDTree(self.points)

    def snap(self, points):
        return self.tree.query(points)

    def nearest(self, homes, places):
        """Metres walked and metres in a straight line from each home to its nearest place."""
        gap_h, at_h = homes if isinstance(homes, tuple) else self.snap(homes)
        gap_p, at_p = self.snap(places)
        # A dummy node joined to every place turns "nearest of many" into one shortest-path run.
        n = self.matrix.shape[0]
        best = pd.Series(gap_p).groupby(at_p).min()
        m = self.matrix.tocoo()
        joined = coo_matrix((np.r_[m.data, best.to_numpy() + 1e-6],
                             (np.r_[m.row, np.full(len(best), n)], np.r_[m.col, best.index])), shape=(n + 1, n + 1))
        reach = dijkstra(joined.tocsr(), directed=False, indices=n)
        return reach[at_h] + gap_h


def main():
    streets, homes, places = (gpd.read_file(DB, layer=x) for x in ("streets", "homes", "services"))
    net = Network(streets)
    snapped = net.snap(xy(homes))
    out = []
    for s in SERVICES:
        p = xy(places[places["service"] == s])
        out.append(pd.DataFrame({"home_id": homes["home_id"], "service": s, "walk_m": net.nearest(snapped, p).round(1),
                                 "straight_m": cKDTree(p).query(xy(homes))[0].round(1)}))
    walk = pd.concat(out, ignore_index=True)
    with sqlite3.connect(DB) as con:
        con.execute("DROP TABLE IF EXISTS walks")
        con.execute("""CREATE TABLE walks (home_id INTEGER REFERENCES homes(home_id), service TEXT,
                       walk_m REAL, straight_m REAL, PRIMARY KEY (home_id, service)) WITHOUT ROWID""")
        con.executemany("INSERT INTO walks VALUES (?,?,?,?)", walk.itertuples(index=False, name=None))
        con.execute("DELETE FROM gpkg_contents WHERE table_name = 'walks'")
        con.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier) VALUES ('walks', 'attributes', 'walks')")
    print("routing points", len(net.points), "| home to street, metres:",
          np.percentile(snapped[0], [50, 90, 99]).round(), "| unreachable", np.isinf(walk["walk_m"]).sum(),
          "| shorter than straight line", (walk["walk_m"] < walk["straight_m"] - 1).sum())
    d = walk.merge(homes[["home_id", "people"]])
    for s, g in d.groupby("service"):
        w = g["people"] / g["people"].sum()
        print(f"{s:14s} walk<=1200 {w[g.walk_m <= 1200].sum():.3f}  straight<=1200 {w[g.straight_m <= 1200].sum():.3f}  median walk {g.walk_m.median():.0f}")


if __name__ == "__main__":
    main()

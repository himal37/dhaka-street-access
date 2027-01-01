"""Add a second, independent list of services to the database: Overture Maps places.

Overture's places come mostly from business pages, not from volunteers walking the streets, so it
has different gaps from OpenStreetMap. Only the parts of each file that touch Dhaka are downloaded.
"""
import io
import re
import sqlite3
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from config import DB, EDGE_M, UTM

RELEASE = "2026-12-16.0"
BUCKET = "https://overturemaps-us-west-2.s3.amazonaws.com/"
MIN_CONFIDENCE = 0.4   # stored; the analysis uses 0.6 and tests other cut-offs
PILE = 8               # this many places on one spot usually means a default location, not an address

KINDS = {
    "School": {"school", "high_school", "elementary_school", "middle_school", "preschool", "private_school",
               "public_school", "religious_school"},
    "Healthcare": {"hospital", "outpatient_care_facility", "doctors_office", "primary_care_or_general_clinic",
                   "family_practice", "pediatric_clinic", "emergency_or_urgent_care_facility", "emergency_room", "urgent_care_clinic"},
    "Pharmacy": {"pharmacy", "drugstore"},
    "Food market": {"grocery_store", "farmers_market", "butcher_shop", "supermarket", "market", "public_market"},
    "Bank or ATM": {"bank_or_credit_union", "bank", "atm"},
}


class RemoteFile(io.RawIOBase):
    """Lets the Parquet reader ask for only the bytes it needs."""

    def __init__(self, url, size):
        self.url, self.size, self.at = url, size, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = {0: 0, 1: self.at, 2: self.size}[whence] + offset
        return self.at

    def read(self, n=-1):
        end = self.size if n < 0 else min(self.at + n, self.size)
        if end <= self.at:
            return b""
        ask = urllib.request.Request(self.url, headers={"Range": f"bytes={self.at}-{end - 1}"})
        with urllib.request.urlopen(ask, timeout=60) as r:
            data = r.read()
        self.at += len(data)
        return data


def fetch(item, box):
    west, south, east, north = box
    f = pq.ParquetFile(RemoteFile(BUCKET + item[0], int(item[1])), pre_buffer=True)
    m = f.metadata
    col = {m.row_group(0).column(i).path_in_schema: i for i in range(m.num_columns)}

    def touches(g):
        s = {c: m.row_group(g).column(col[f"bbox.{c}"]).statistics for c in ("xmin", "xmax", "ymin", "ymax")}
        return s["xmin"].min <= east and s["xmax"].max >= west and s["ymin"].min <= north and s["ymax"].max >= south
    groups = [g for g in range(m.num_row_groups) if touches(g)]
    if not groups:
        return None
    t = f.read_row_groups(groups, columns=["id", "names", "taxonomy", "confidence", "sources", "operating_status", "bbox"])
    b = t["bbox"].combine_chunks()
    x, y = pc.struct_field(b, "xmin"), pc.struct_field(b, "ymin")
    inside = pc.and_(pc.and_(pc.greater(x, west), pc.less(x, east)), pc.and_(pc.greater(y, south), pc.less(y, north)))
    return t.filter(inside)


def main():
    areas = gpd.read_file(DB, layer="areas")
    zone = areas.union_all().buffer(EDGE_M)
    box = gpd.GeoSeries([zone], crs=UTM).to_crs(4326).total_bounds
    listing = f"{BUCKET}?list-type=2&prefix=release/{RELEASE}/theme=places/"
    with urllib.request.urlopen(listing, timeout=60) as r:
        files = re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", r.read().decode())
    with ThreadPoolExecutor(8) as pool:
        rows = pa.concat_tables([t for t in pool.map(lambda f: fetch(f, box), files) if t], promote_options="default").to_pylist()
    kind_of = {c: k for k, cs in KINDS.items() for c in cs}
    d = pd.DataFrame([{"overture_id": r["id"], "name": (r["names"] or {}).get("primary"),
                       "service": kind_of.get((r["taxonomy"] or {}).get("primary")), "confidence": r["confidence"],
                       "origin": r["sources"][0]["dataset"], "licence": r["sources"][0]["license"],
                       "closed": "closed" in (r["operating_status"] or ""), "x": r["bbox"]["xmin"], "y": r["bbox"]["ymin"]} for r in rows])
    pile = d.groupby([d["x"].round(5), d["y"].round(5)])["x"].transform("size") >= PILE
    print(len(d), "places of all kinds; on a shared default spot:", int(pile.sum()))
    d = d[d["service"].notna() & ~pile & ~d["closed"] & (d["confidence"] >= MIN_CONFIDENCE)].drop(columns="closed")
    g = gpd.GeoDataFrame(d.drop(columns=["x", "y"]), geometry=gpd.points_from_xy(d["x"], d["y"]), crs=4326).to_crs(UTM)
    g = g[g.within(zone)].reset_index(drop=True)
    hit = g.sjoin(areas[["area_id", "geometry"]], how="left", predicate="within")
    g["area_id"] = hit[~hit.index.duplicated()]["area_id"].astype("Int64")
    g.to_file(DB, layer="places_overture", driver="GPKG")
    with sqlite3.connect(DB) as con:
        con.execute("CREATE INDEX IF NOT EXISTS idx_overture_service ON places_overture(service)")
    print(g["service"].value_counts().to_dict(), "| confidence 0.6 or more:", int((g["confidence"] >= 0.6).sum()))


if __name__ == "__main__":
    main()

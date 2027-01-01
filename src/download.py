"""Download the raw data from the Humanitarian Data Exchange into data/raw (about 350 MB, 4 GB unpacked)."""
import json
import shutil
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from config import RAW

HDX = "https://data.humdata.org/api/3/action/package_show?id="
FILES = [  # dataset, how the file's address ends, what to keep from it
    ("hotosm_bgd_roads", "osm_gpkg.zip", "roads.gpkg"),
    ("hotosm_bgd_railways", "osm_gpkg.zip", "railways.gpkg"),
    ("hotosm_bgd_health_facilities", "osm_gpkg.zip", "health_facilities.gpkg"),
    ("hotosm_bgd_education_facilities", "osm_gpkg.zip", "education_facilities.gpkg"),
    ("hotosm_bgd_points_of_interest", "osm_gpkg.zip", "points_of_interest.gpkg"),
    ("cod-ab-bgd", "boundaries.geojson.zip", "bgd_admin3.geojson"),
    ("cod-ps-bgd", "adm3_2022.csv", "bgd_admpop_adm3_2022.csv"),
    ("bangladesh-subnational-boundaries-and-tabular-data", "gdb.zip", "Bangladesh.gdb"),
    ("bangladesh-high-resolution-population-density-maps-demographic-estimates", "general_2020_geotiff.zip", "bgd_general_2020.tif"),
]


def fetch(dataset, ending, keep):
    if (RAW / keep).exists():
        return f"already here: {keep}"
    with urllib.request.urlopen(HDX + dataset, timeout=60) as r:
        url = next(x["url"] for x in json.load(r)["result"]["resources"] if x["url"].endswith(ending))
    with tempfile.TemporaryDirectory(dir=RAW) as tmp:
        got = Path(tmp) / "download"
        with urllib.request.urlopen(url, timeout=120) as r, open(got, "wb") as f:
            shutil.copyfileobj(r, f)
        if ending.endswith(".zip"):
            with zipfile.ZipFile(got) as z:
                z.extractall(tmp, [n for n in z.namelist() if keep in Path(n).parts])
            got = next(Path(tmp).rglob(keep))
        shutil.move(got, RAW / keep)
    return f"downloaded: {keep}"


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda f: fetch(*f), FILES):
            print(line)

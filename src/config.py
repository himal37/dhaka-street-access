"""Paths and choices shared by every script."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, DATA = ROOT / "data" / "raw", ROOT / "data"
RESULTS, FIGURES = ROOT / "results", ROOT / "figures"
DB = DATA / "dhaka_access.gpkg"

UTM = "EPSG:32646"          # metres, zone 46N
EDGE_M = 2500               # keep streets and services this far outside the city, so its edge is not cut off
NOT_WALKABLE = {"motorway", "motorway_link", "construction", "proposed", "rest_area", "elevator", "corridor"}

WALK_M_PER_MIN = 80         # 4.8 km/h
LIMIT_M = 15 * WALK_M_PER_MIN

HEALTH = {"hospital", "clinic", "doctors", "health_post"}
FOOD_SHOPS = {"supermarket", "greengrocer", "butcher", "seafood"}
EVERYDAY = ["School", "Healthcare", "Pharmacy", "Food market", "Bank or ATM"]
SERVICES = EVERYDAY + ["Metro station"]

# 2022 census, Bangladesh Bureau of Statistics
CENSUS_2022 = {"Dhaka North": 5_979_537, "Dhaka South": 4_299_345}

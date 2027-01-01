# How far is a 15 minute walk in Dhaka?

Planners often draw a circle around a metro station or a school and count everyone inside it. People walk along streets, not in straight lines. This project measures the difference for 10.3 million residents, using 4,661 km of Dhaka's streets.

Personal practice project using methods I learned in my MS courses at East West University: Programming for Data Science, Statistical Methods and Database Management.

## Main findings

1. **About 11% of residents live within a 15 minute walk of a metro station. A circle says 22%.** That is 1.1 million people counted by mistake.
2. **To match a real 1,200 m walk, draw a circle of about 800 m** (750 to 820 m, depending on the service).
3. **A typical walk to an everyday service is 40 to 50% longer than the straight line.** More dead ends make it slightly longer: about 1% for every 10 percentage points.
4. **How far away services are matters far more than street layout.** Nearly all the difference in walking distance between homes comes from distance, not from detours.
5. **Part of the "service gap" is a gap in the map.** On OpenStreetMap, 67% of residents have all five everyday services within 15 minutes. Adding a second map raises this to 78%. Darus Salam goes from 65% to 87%.
6. **Nine thanas with 3.1 million people stay low on both maps**, including Demra, Khilkhet, Jatrabari and Kadamtali. They are the best places for a field check.
7. **For slower walkers the metro is much further.** Only about 3% of older residents live within 700 m of a station.

![Metro walking access](figures/metro_map.png)
![Circle or walk](figures/circle_or_walk.png)
![Street patterns](figures/street_patterns.png)
![Residents near each station](figures/metro_stations.png)
![Mapped services and access](figures/map_gaps.png)
![Two maps compared](figures/two_maps.png)

## Results

| Service | 15 minute walk | Range (95%) | Circle, 1,200 m | Circle that matches the walk |
|---|---|---|---|---|
| School | 87% | 79% to 92% | 95% | 750 m |
| Healthcare | 78% | 66% to 88% | 86% | 790 m |
| Pharmacy | 75% | 62% to 85% | 83% | 800 m |
| Food market | 82% | 72% to 89% | 91% | 790 m |
| Bank or ATM | 83% | 73% to 91% | 91% | 810 m |
| Metro station | 11% | 5% to 19% | 22% | 820 m |

The range comes from redrawing whole thanas (bootstrap). It covers differences between thanas, not missing map data. The shares for everyday services are minimums, because unmapped places are not counted. All 16 metro stations in the data are included, so that result does not have this problem.

## Checks

| Change | Metro, walk | Metro, circle | Matching circle, as a share of the walk |
|---|---|---|---|
| Main result | 11% | 22% | 66% |
| Slower walk, 4 km/h | 8% | 16% | 65% |
| Faster walk, 5.5 km/h | 15% | 27% | 67% |
| People spread by the grid alone | 11% | 22% | 66% |
| Without the five largest outer thanas | 13% | 26% | 66% |
| Metro entrances 100 m nearer than the station point | 13% | 22% | 67% |
| No walking along trunk roads | 9% | 22% | 60% |
| 25% of everyday services removed at random | 11% | 22% | 66% |
| 50% of everyday services removed at random | 11% | 22% | 66% |

The metro share moves between 8% and 15%, and the circle is always 1.7 to 2.5 times larger.

## What recent research adds

Three ideas from studies published in 2025 and 2026 are applied here:

| Idea | What was done | Result |
|---|---|---|
| Test the map itself ([Boeing et al., 2026](https://arxiv.org/pdf/2610.27390)) | Added Overture Maps, which is built mostly from business pages, and recalculated every walk | 67% rises to 78%. It is 72% to 81% depending on how strictly places are filtered |
| Use the distance in the UN indicator, 1,000 m to metro ([UN metadata](https://unstats.un.org/sdgs/metadata/files/Metadata-11-02-01.pdf)) | Counted residents at 700, 1,000 and 1,200 m for all 16 stations | 8% of residents at 1,000 m. A walk reaches 19% to 56% of the people in a station's 1,200 m circle |
| One speed does not fit everyone ([Dong et al., 2026](https://trid.trb.org/View/2710228)) | Used 700 m for residents aged 60 or over | All five services: 79% of older residents at 1,200 m, 54% at 700 m |

The 700 m walk was measured in Shanghai, so it is a scenario for Dhaka. Older residents are placed using one share for each thana, not their real addresses. Full tables: [stations](results/metro_stations.csv), [thanas on two maps](results/two_maps_by_thana.csv), [older residents](results/older_residents.csv).

## Data

| What | Source | Licence |
|---|---|---|
| Streets, services, stations | [OpenStreetMap exports](https://data.humdata.org/dataset/hotosm_bgd_roads) by the Humanitarian OpenStreetMap Team, 1 December 2026 | ODbL |
| Second list of services | [Overture Maps places](https://github.com/OvertureMaps/data), release 2026-12-16.0 | CDLA-Permissive 2.0, Apache 2.0 and CC0 |
| Where people live | [Meta 30 m population grid](https://data.humdata.org/dataset/bangladesh-high-resolution-population-density-maps-demographic-estimates), 2020 | CC BY |
| Split between thanas | [UNFPA and U.S. Census Bureau estimates](https://data.humdata.org/dataset/cod-ps-bgd), 2022 | CC BY-IGO |
| City totals | 2022 census: Dhaka North 5,979,537 and Dhaka South 4,299,345 ([Prothom Alo](https://en.prothomalo.com/bangladesh/city/fzkq4hv4k7)) | |
| City boundaries | [Subnational boundaries](https://data.humdata.org/dataset/cod-ab-bgd) | CC BY-IGO |
| Thana boundaries, 2011 | [U.S. Census Bureau](https://data.humdata.org/dataset/bangladesh-subnational-boundaries-and-tabular-data) | CC BY |

The grid alone puts too many people in some thanas (183,000 in Shahbagh, against 68,000 in the estimates). The thana estimates add up to 12.6 million, more than the census counted. So the grid sets the location within a thana, the estimates set the split between thanas, and the census sets each city's total.

`data/dhaka_access.gpkg` is built from OpenStreetMap, so it is shared under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). © OpenStreetMap contributors. The separate `places_overture` layer keeps its own licences, listed for each place.

Overture places with a confidence under 0.6 are not used. Spots shared by 8 or more places are removed too (23% of all places), because they are usually a default location and not an address.

## Methods

| Step | Method |
|---|---|
| Street network | Streets join only where they share a mapped point, so a flyover does not connect to the road below. Simplified with OSMnx |
| Walking distance | Dijkstra shortest paths from 28,903 blocks of homes to the nearest service of each kind |
| Database | GeoPackage (SQLite) with seven linked tables and spatial indexes. Questions in [queries.sql](src/queries.sql) |
| Street pattern | Junction density, dead ends and street direction (entropy) for each thana |
| What lengthens a walk | Regression on 961 squares of 500 m, with clustered errors, Moran's I and a block bootstrap |
| Distance or layout? | Exact split of the variance of log walking distance |

Walking speed is 4.8 km/h, so 15 minutes is 1,200 m. Motorways are left out. Streets and services up to 2.5 km outside the city are kept, so homes near the edge are treated fairly.

## Limits

- OpenStreetMap is made by volunteers. Missing shops lower access, and missing lanes make walks look longer.
- Both maps can miss the same small shop. "Low on both maps" is a reason to visit, not proof that services are missing.
- Distance is not comfort. Footpath quality, crossings, heat, flooding, safety and gates are not in the data.
- Metro stations are single points, not entrances. Moving them 100 m closer raises the share from 11% to 13%.
- The regression shows associations. It does not say what would happen if a dead end were opened.
- Thanas use 2011 boundaries, so newer ones such as Banani and Bhatara are inside older ones.

## Notebooks

| Notebook | Question |
|---|---|
| [1. Street network](notebooks/01_street_network.ipynb) | How do street patterns differ across Dhaka? |
| [2. Spatial SQL](notebooks/02_spatial_sql.ipynb) | Can one small database answer planning questions? |
| [3. Statistics](notebooks/03_statistics.ipynb) | What makes a walk longer than it looks? |
| [4. Two maps and slower walkers](notebooks/04_two_maps_and_slower_walkers.ipynb) | Can we trust the map, and who walks slower? |

The statistical methods follow *An Introduction to Statistical Learning with Python* (James and others, 2023).

## Run it

The database is included, so the analysis runs without the raw data.

```bash
pip install -r requirements.txt
python src/analysis.py
python src/trends.py
python src/run_queries.py
python src/figures.py
```

Chart colours are set in [themes.py](src/themes.py): `violet`, `green`, `blue` and `dark`. Change `DEFAULT` to switch every chart, or run `python src/figures.py all` to draw them all. The other three are in [figures/themes](figures/themes).

To rebuild the database, first run `python src/download.py`, `python src/build_db.py`, `python src/access.py` and `python src/overture.py`. The raw files need about 4 GB. The download gets the newest map, so results will shift a little.

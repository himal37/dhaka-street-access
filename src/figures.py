"""Draw the README figures.

Default theme:  python src/figures.py
Another theme:  python src/figures.py dark   (saved in figures/themes/dark/)
Every theme:    python src/figures.py all
"""
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patheffects import withStroke

from analysis import load
from config import FIGURES, LIMIT_M, RESULTS
from themes import DEFAULT, THEMES, style

T, OUT, HALO = THEMES[DEFAULT], FIGURES, []
SOURCE = "Streets and services: OpenStreetMap contributors, December 2026."
PEOPLE = " People: Meta grid, UNFPA/USCB thana estimates, 2022 census city totals."


def use(name):
    """Switch every chart to one theme."""
    global T, OUT, HALO
    T = THEMES[name]
    OUT = FIGURES if name == DEFAULT else FIGURES / "themes" / name
    OUT.mkdir(parents=True, exist_ok=True)
    HALO = [withStroke(linewidth=2.5, foreground=T["paper"])]
    plt.rcParams.update({**style(name), "font.family": "DejaVu Sans", "font.size": 10, "grid.linewidth": 0.8,
                         "xtick.major.size": 0, "ytick.major.size": 0})


def finish(fig, title, subtitle, name, top=0.86, note=SOURCE + PEOPLE):
    fig.text(0.02, 0.985, title, fontsize=13, fontweight="bold", va="top")
    fig.text(0.02, 0.985 - 0.32 / fig.get_figheight(), subtitle, color=T["muted"], va="top")
    fig.text(0.02, 0.01, note, color=T["muted"], fontsize=7.5, va="bottom")
    fig.tight_layout(rect=(0, 0.035, 1, top), h_pad=2.5)
    fig.savefig(OUT / name, dpi=160)
    plt.close(fig)


def metro_map(L):
    walk, circle = L["walk_m"]["Metro station"] <= LIMIT_M, L["straight_m"]["Metro station"] <= LIMIT_M
    stations = L["services"].query("service == 'Metro station'")
    fig, ax = plt.subplots(figsize=(7.2, 10))
    main = L["streets"][~L["streets"]["highway"].isin(["service", "footway", "path", "steps", "track"])]
    main.plot(ax=ax, color=T["street"], linewidth=0.3)
    h = L["homes"]
    h[circle & ~walk].plot(ax=ax, color=T["second"], markersize=2.2, marker="s", linewidth=0)
    h[walk].plot(ax=ax, color=T["first"], markersize=2.2, marker="s", linewidth=0)
    stations.buffer(LIMIT_M).boundary.plot(ax=ax, color=T["ink"], linewidth=0.7, linestyle=(0, (4, 3)))
    stations.plot(ax=ax, color=T["ink"], markersize=26, edgecolor=T["paper"], linewidth=1, zorder=5)
    names = {"Bijoy Sarawni": "Bijoy Sarani", "Bangladesh Secretariat": "Secretariat"}
    for s in stations.itertuples():
        ax.annotate(names.get(s.name_en, s.name_en), (s.geometry.x, s.geometry.y), xytext=(6, 0), textcoords="offset points", fontsize=7.5,
                    va="center", path_effects=HALO, zorder=6)
    x0, y0, x1, y1 = stations.total_bounds
    ax.set(xlim=(x0 - 2600, x1 + 2600), ylim=(y0 - 2200, y1 + 1800))
    ax.set_axis_off()
    keys = [Line2D([], [], color=c, marker="s", linestyle="", markersize=7, label=t) for c, t in (
        (T["first"], "Homes within a 15 minute walk"), (T["second"], "Inside the circle, but a longer walk"))]
    keys.append(Line2D([], [], color=T["ink"], linewidth=0.9, linestyle=(0, (4, 3)), label="1,200 m circle"))
    ax.legend(handles=keys, loc="lower left", fontsize=8.5, frameon=True, facecolor=T["paper"], edgecolor="none", framealpha=0.9)
    p = h["people"]
    finish(fig, "Half the people inside metro circles are not within a real walk",
           f"Metro Line 6. Circles reach {np.average(circle, weights=p):.0%} of residents; a 15 minute walk along streets reaches "
           f"{np.average(walk, weights=p):.0%}", "metro_map.png", 0.94, SOURCE + "\n" + PEOPLE.strip())


def circle_or_walk():
    d = pd.read_csv(RESULTS / "access_by_service.csv").query("service != 'All five everyday services'").sort_values("share_walk")
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.hlines(y, d["share_walk"], d["share_circle"], color=T["axis"], linewidth=2)
    ax.scatter(d["share_walk"], y, s=70, color=T["first"], edgecolor=T["paper"], linewidth=1.5, zorder=3, label="Walk along streets")
    ax.scatter(d["share_circle"], y, s=70, color=T["second"], edgecolor=T["paper"], linewidth=1.5, zorder=3, label="Circle on a map")
    for i, (a, b) in enumerate(zip(d["share_walk"], d["share_circle"])):
        ax.text(a - 0.018, i, f"{a:.0%}", ha="right", va="center", fontsize=9)
        ax.text(b + 0.018, i, f"{b:.0%}", ha="left", va="center", fontsize=9)
    ax.set_yticks(y, d["service"], color=T["ink"])
    ax.set(xlim=(0, 1.05), ylim=(-0.6, len(d) - 0.1), xlabel="Share of residents within 1,200 m")
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower center", ncols=2, fontsize=9, bbox_to_anchor=(0.5, 0.98))
    finish(fig, "Circles overstate walking access for every service",
           "1,200 m is a 15 minute walk. Everyday services count only places on the map, so their shares are minimums",
           "circle_or_walk.png", 0.87)


def street_patterns(L):
    """One square kilometre from each of four thanas, at the same scale."""
    area = pd.read_csv(RESULTS / "access_by_area.csv").set_index("area")
    centres = {"Uttara": "planned grid", "Pallabi": "planned blocks", "Bangshal": "old city lanes", "Dakshinkhan": "irregular edge"}
    fig, axes = plt.subplots(2, 2, figsize=(8, 9.8))
    for ax, (name, kind) in zip(axes.flat, centres.items()):
        shape = L["areas"].set_index("area").geometry[name]
        n = L["nodes"][L["nodes"].within(shape) & (L["nodes"]["streets"] >= 3)]
        c = n.geometry.x.median(), n.geometry.y.median()
        L["streets"].cx[c[0] - 500:c[0] + 500, c[1] - 500:c[1] + 500].plot(ax=ax, color=T["ink"], linewidth=0.9)
        ax.set(xlim=(c[0] - 500, c[0] + 500), ylim=(c[1] - 500, c[1] + 500), xticks=[], yticks=[], xlabel="", ylabel="")
        for side in ax.spines.values():
            side.set(visible=True, color=T["axis"])
        a = area.loc[name]
        ax.set_title(f"{name}: {kind}", loc="left", fontsize=10.5, fontweight="bold", color=T["ink"], pad=20)
        ax.text(0, 1.015, f"{a['junctions_km2']:.0f} junctions per km², {a['dead_end_share']:.0%} dead ends", transform=ax.transAxes,
                fontsize=8.5, color=T["muted"], va="bottom")
    finish(fig, "Four street patterns in Dhaka", "Each box is 1 km wide. Numbers are for the whole thana", "street_patterns.png", 0.94, SOURCE)


def map_gaps():
    d = pd.read_csv(RESULTS / "access_by_area.csv")
    fig, ax = plt.subplots(figsize=(8, 5.2))
    ax.scatter(d["services_per_10k"], d["all_five"], s=d["people"] / 2500, color=T["first"], alpha=0.75, edgecolor=T["paper"], linewidth=1.2)
    shift = {"Demra": (0, 14), "Khilkhet": (0, 13), "Badda": (0, 20), "Jatrabari": (0, 17), "Chak Bazar": (0, -16),
             "Biman Bandar": (0, -13), "Pallabi": (0, -22), "Dhanmondi": (4, 12), "Uttar Khan": (2, 11), "Turag": (0, 13)}
    for name, xy in shift.items():
        r = d.set_index("area").loc[name]
        ax.annotate(name, (r["services_per_10k"], r["all_five"]), xytext=xy, textcoords="offset points", fontsize=8.5, ha="center",
                    va="center", path_effects=HALO)
    ax.set_xscale("log")
    ax.set_xticks([0.5, 1, 2, 5, 10, 20, 40], ["0.5", "1", "2", "5", "10", "20", "40"])
    ax.minorticks_off()
    ax.yaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.set(ylim=(-0.09, 1.13), xlabel="Everyday services on the map, per 10,000 residents (log scale)",
           ylabel="Residents with all five within 15 minutes")
    finish(fig, "Thanas with low access are mostly the thinly mapped ones",
           "Each dot is a thana, sized by residents. Low scores on the left may be gaps in the map, not in the city",
           "map_gaps.png", 0.88)


def two_maps():
    d = pd.read_csv(RESULTS / "two_maps_by_thana.csv").query("openstreetmap < 0.7").sort_values("either")
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.hlines(y, d["openstreetmap"], d["either"], color=T["axis"], linewidth=2)
    ax.scatter(d["openstreetmap"], y, s=70, color=T["first"], edgecolor=T["paper"], linewidth=1.5, zorder=3, label="OpenStreetMap only")
    ax.scatter(d["either"], y, s=70, color=T["second"], edgecolor=T["paper"], linewidth=1.5, zorder=4, label="With Overture Maps added")
    for i, (a, b) in enumerate(zip(d["openstreetmap"], d["either"])):
        ax.text(b + 0.02, i, f"{b:.0%}", va="center", fontsize=9)
    ax.set_yticks(y, d["area"], color=T["ink"])
    ax.set(xlim=(-0.03, 1.05), ylim=(-0.6, len(d) - 0.3), xlabel="Residents with all five everyday services within 15 minutes")
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower center", ncols=2, fontsize=9, bbox_to_anchor=(0.45, 0.99))
    finish(fig, "A second map lifts many thanas, but the outer ones stay low",
           "The thanas under 70% on OpenStreetMap. Places missing from both maps are still not counted", "two_maps.png", 0.9,
           "Places: OpenStreetMap contributors and Overture Maps, December 2026." + PEOPLE)


def metro_stations():
    d = pd.read_csv(RESULTS / "metro_stations.csv").iloc[:-1][::-1]
    y, k = np.arange(len(d)), 1000
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh(y, d["circle 1,200 m"] / k, height=0.72, color=T["soft"], label="1,200 m circle")
    ax.barh(y, d["walk 1,200 m"] / k, height=0.72, color=T["pale"], label="1,200 m walk (15 minutes)")
    ax.barh(y, d["walk 700 m"] / k, height=0.72, color=T["deep"], label="700 m walk (slower walkers)")
    for i, (w, c) in enumerate(zip(d["walk 1,200 m"], d["circle 1,200 m"])):
        ax.text(c / k + 5, i, f"{w / c:.0%}", va="center", fontsize=9)
    ax.set_yticks(y, d["station"], color=T["ink"])
    ax.set(xlim=(0, 495), xlabel="Residents (thousands). Labels: share of the circle that a real walk reaches")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower center", ncols=3, fontsize=8.5, bbox_to_anchor=(0.42, 0.99))
    finish(fig, "Every metro station reaches far fewer people than its circle",
           "Line 6 stations from north to south. Catchments overlap, so people near two stations are counted at both",
           "metro_stations.png", 0.91)


if __name__ == "__main__":
    asked = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    L = load()
    for theme in THEMES if asked == "all" else [asked]:
        use(theme)
        metro_map(L)
        circle_or_walk()
        street_patterns(L)
        map_gaps()
        two_maps()
        metro_stations()

"""Colour themes for every chart. To switch the whole project, change DEFAULT.

Each pair of main colours was checked for red-green and blue-yellow colour blindness.
"""
DEFAULT = "violet"

LIGHT = {"paper": "#ffffff", "ink": "#191919", "muted": "#666666", "grid": "#e7e7e7", "axis": "#c2c2c2",
         "street": "#dcdcdc", "soft": "#e0e0e0"}
THEMES = {
    # first: real walks. second: the comparison. pale and deep: lighter and darker steps of the first.
    "violet": {**LIGHT, "first": "#5b4bc4", "second": "#e08a00", "pale": "#b3a9ea", "deep": "#35288a"},
    "green": {**LIGHT, "first": "#1b7a43", "second": "#b5479d", "pale": "#93cba9", "deep": "#0d4a27"},
    "blue": {**LIGHT, "first": "#257de0", "second": "#f47230", "pale": "#8db9ee", "deep": "#174f94"},
    "dark": {"paper": "#15191f", "ink": "#f2f2f2", "muted": "#a9b0ba", "grid": "#2b313a", "axis": "#4a525e",
             "street": "#343b46", "soft": "#3a424e", "first": "#4d9df0", "second": "#d97a2b", "pale": "#2f6cb0", "deep": "#a9d0fb"},
}


def style(name=DEFAULT):
    """Matplotlib settings for a theme."""
    t = THEMES[name]
    return {"text.color": t["ink"], "axes.labelcolor": t["muted"], "axes.titlecolor": t["ink"], "xtick.color": t["muted"],
            "ytick.color": t["muted"], "axes.edgecolor": t["axis"], "axes.facecolor": t["paper"], "figure.facecolor": t["paper"],
            "savefig.facecolor": t["paper"], "grid.color": t["grid"], "axes.grid": True, "axes.axisbelow": True,
            "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False}

"""Run every query in queries.sql and print the answers."""
import re
import sqlite3
from pathlib import Path

import pandas as pd

from config import DB


def queries():
    text = (Path(__file__).parent / "queries.sql").read_text()
    return dict(re.findall(r"-- name: (\w+)\n(.*?;)", text, flags=re.S))


if __name__ == "__main__":
    with sqlite3.connect(DB) as con:
        for name, sql in queries().items():
            print(f"\n{name}\n{pd.read_sql(sql, con).to_string(index=False)}")

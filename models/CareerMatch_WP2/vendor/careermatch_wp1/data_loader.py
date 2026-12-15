"""Load every original CSV value without identifier coercion."""
import csv
import hashlib
from pathlib import Path
import pandas as pd


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_table(path):
    path = Path(path)
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        header = next(csv.reader(f), [])
    if len(header) != len(set(header)):
        raise ValueError(f"Duplicate column names: {path.name}")
    # Empty source cells stay empty strings; literal NA/null are not erased.
    return pd.read_csv(path, dtype="string", keep_default_na=False, encoding="utf-8-sig")


def load_datasets(input_dir):
    return {name: load_table(Path(input_dir) / f"{name}.csv") for name in ("cv", "job", "matches")}

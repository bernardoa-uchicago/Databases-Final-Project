import csv
import json
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import config  # noqa: E402


def data_path(name):
    d = config.DATA_DIR if os.path.isabs(config.DATA_DIR) else os.path.join(ROOT, config.DATA_DIR)
    return os.path.join(d, name)


def read_csv(table):
    """yields (columns, rows) with '' converted to None"""
    with open(data_path(f"{table}.csv"), newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        cols = next(r)
        rows = [[v if v != "" else None for v in row] for row in r]
    return cols, rows


def read_dicts(table):
    cols, rows = read_csv(table)
    return [dict(zip(cols, r)) for r in rows]


def read_jsonl(name):
    with open(data_path(name), encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def parse_ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")


def batches(rows, n):
    for i in range(0, len(rows), n):
        yield rows[i:i + n]

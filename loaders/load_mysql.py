"""Create the MySQL schema and load the generated CSV files.

python loaders/load_mysql.py                 # schema + data (no extra indexes)
python loaders/load_mysql.py --with-indexes  # also run schema/mysql_indexes.sql
python loaders/load_mysql.py --indexes-only  # only add the extra indexes (after measuring "before")
"""
import argparse
from getpass import getpass
import os
import time

import mysql.connector

from common import ROOT, batches, config, read_csv

# parents before children, so every foreign key already exists
TABLES = ["category", "customer", "address", "method", "shipping", "item", "item_variant", "session",
          "cart", "cart_item", "orders", "order_item", "payment", "shipment", "returns", "return_item"]


def run_sql_file(cur, path):
    with open(path, encoding="utf-8") as f:
        lines = [l for l in f if not l.strip().startswith("--")]
    for stmt in "".join(lines).split(";"):
        if stmt.strip():
            cur.execute(stmt)


def main(with_indexes=False, indexes_only=False):
    settings = config.MYSQL.copy()
    if settings["password"] is None:
        settings["password"] = getpass(f"MySQL password for {settings['user']}: ")
    conn = mysql.connector.connect(**settings, allow_local_infile=False, autocommit=False)
    cur = conn.cursor()
    if not indexes_only:
        run_sql_file(cur, os.path.join(ROOT, "schema", "mysql_schema.sql"))
        conn.commit()
        cur.execute(f"USE {config.MYSQL_DB}")
        for t in TABLES:
            start = time.time()
            cols, rows = read_csv(t)
            sql = f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
            for chunk in batches(rows, 5000):
                cur.executemany(sql, chunk)
                conn.commit()
            print(f"  mysql {t:<13} {len(rows):>8} rows  ({time.time() - start:.1f}s)")
    if with_indexes or indexes_only:
        run_sql_file(cur, os.path.join(ROOT, "schema", "mysql_indexes.sql"))
        conn.commit()
        print("  mysql extra indexes created")
    cur.execute(f"USE {config.MYSQL_DB}")
    cur.execute("ANALYZE TABLE " + ", ".join(TABLES))
    cur.fetchall()
    conn.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--with-indexes", action="store_true")
    p.add_argument("--indexes-only", action="store_true")
    a = p.parse_args()
    main(a.with_indexes, a.indexes_only)

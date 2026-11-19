"""Load all four databases from the files in data/.

python loaders/load_all.py                 # without the extra task indexes ("before" measurements)
python loaders/load_all.py --with-indexes  # with them
"""
import argparse
import time

import load_mongo
import load_mysql
import load_neo4j
import load_redis

p = argparse.ArgumentParser()
p.add_argument("--with-indexes", action="store_true")
a = p.parse_args()

t = time.time()
print("MySQL");   load_mysql.main(with_indexes=a.with_indexes)
print("MongoDB"); load_mongo.main(with_indexes=a.with_indexes)
print("Redis");   load_redis.main()
print("Neo4j");   load_neo4j.main()
print(f"done in {time.time() - t:.0f}s")

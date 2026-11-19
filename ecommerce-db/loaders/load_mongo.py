"""Create the MongoDB collections (same as schema/mongodb_setup.js) and load item_spec + events.

python loaders/load_mongo.py                 # collections + data (only the unique item_id index)
python loaders/load_mongo.py --with-indexes  # also the indexes from schema/mongodb_indexes.js
python loaders/load_mongo.py --indexes-only
"""
import argparse
import time

from pymongo import ASCENDING, DESCENDING, MongoClient

from common import config, parse_ts, read_jsonl

ITEM_SPEC_VALIDATOR = {"$jsonSchema": {
    "bsonType": "object",
    "required": ["item_id", "name", "category", "department", "attributes"],
    "properties": {
        "item_id": {"bsonType": "int"}, "name": {"bsonType": "string"},
        "category": {"bsonType": "string"}, "department": {"bsonType": "string"},
        "attributes": {"bsonType": "object"}, "available_sizes": {"bsonType": "array"},
        "available_colors": {"bsonType": "array"}, "size_comparison": {"bsonType": "array"},
    }}}
EVENTS_VALIDATOR = {"$jsonSchema": {
    "bsonType": "object",
    "required": ["customer_id", "type", "ts"],
    "properties": {
        "customer_id": {"bsonType": "int"}, "session_id": {"bsonType": "string"},
        "device": {"enum": ["tablet", "laptop", "mobile", "desktop"]},
        "type": {"enum": ["view", "search", "click", "add_to_cart", "remove_from_cart"]},
        "item_id": {"bsonType": "int"}, "variant_id": {"bsonType": "int"},
        "query": {"bsonType": "string"}, "results_count": {"bsonType": "int"},
        "source": {"bsonType": "string"}, "position": {"bsonType": "int"},
        "duration_ms": {"bsonType": "int"}, "quantity": {"bsonType": "int"}, "ts": {"bsonType": "date"},
    }}}


def extra_indexes(db):
    db.item_spec.create_index([("department", ASCENDING)])
    db.events.create_index([("customer_id", ASCENDING), ("type", ASCENDING), ("ts", DESCENDING)])
    db.events.create_index([("type", ASCENDING), ("item_id", ASCENDING)])
    print("  mongo extra indexes created")


def main(with_indexes=False, indexes_only=False):
    db = MongoClient(config.MONGO_URI)[config.MONGO_DB]
    if not indexes_only:
        for name, validator in [("item_spec", ITEM_SPEC_VALIDATOR), ("events", EVENTS_VALIDATOR)]:
            db.drop_collection(name)
            db.create_collection(name, validator=validator)
        db.item_spec.create_index([("item_id", ASCENDING)], unique=True)

        start = time.time()
        docs = list(read_jsonl("item_spec.jsonl"))
        db.item_spec.insert_many(docs, ordered=False)
        print(f"  mongo item_spec {len(docs):>8} docs  ({time.time() - start:.1f}s)")

        start, n, buf = time.time(), 0, []
        for e in read_jsonl("events.jsonl"):
            e["ts"] = parse_ts(e["ts"])
            buf.append(e)
            if len(buf) == 10_000:
                db.events.insert_many(buf, ordered=False)
                n += len(buf)
                buf = []
        if buf:
            db.events.insert_many(buf, ordered=False)
            n += len(buf)
        print(f"  mongo events    {n:>8} docs  ({time.time() - start:.1f}s)")
    if with_indexes or indexes_only:
        extra_indexes(db)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--with-indexes", action="store_true")
    p.add_argument("--indexes-only", action="store_true")
    a = p.parse_args()
    main(a.with_indexes, a.indexes_only)

import mysql.connector
from pymongo import MongoClient
import redis
from neo4j import GraphDatabase
from datetime import datetime, timedelta

mysql_db = mysql.connector.connect(host="127.0.0.1", user="root", password="password", database="ecommerce")
mongo_db = MongoClient("localhost", 27017)["ecommerce"]

# Q2
cur = mysql_db.cursor()
cur.execute("SELECT customer_id FROM customer WHERE email = 'sarah.johnson@example.com'")
sarah_id = cur.fetchone()[0]

six_months_ago = datetime.now() - timedelta(days=183)
pipeline = [
    {"$match": {"customer_id": sarah_id, "type": "view", "ts": {"$gte": six_months_ago}}},
    {"$sort": {"ts": -1}},
    {"$group": {"_id": "$item_id", "last_viewed": {"$first": "$ts"}}},
    {"$sort": {"last_viewed": -1}},
    {"$limit": 5},
    {"$lookup": {"from": "item_spec", "localField": "_id", "foreignField": "item_id", "as": "item"}},
]
for row in mongo_db.events.aggregate(pipeline):
    print(row["last_viewed"], row["_id"], row["item"][0]["name"])

# Q3
redis_db = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)
keys = list(redis_db.scan_iter(match="stock:*"))
values = redis_db.mget(keys)
low_stock = {}
for key, value in zip(keys, values):
    stock = int(value)
    if stock < 5:
        variant_id = int(key.split(":")[1])
        low_stock[variant_id] = stock

if low_stock:
    cur = mysql_db.cursor(dictionary=True)
    id_list = ",".join(str(v) for v in low_stock)
    cur.execute(f"SELECT item_variant.variant_id, item.name, item_variant.size, item_variant.color \
    FROM item_variant JOIN item ON item.item_id = item_variant.item_id \
    WHERE item_variant.variant_id IN ({id_list})")

    for row in cur.fetchall():
        print(low_stock[row["variant_id"]], row["name"], row["size"], row["color"])
else:
    print("No variants with fewer than 5 units in stock")

for row in cur.fetchall():
    print(low_stock[row["variant_id"]], row["name"], row["size"], row["color"])

# Q6
cur = mysql_db.cursor()
cur.execute("SELECT customer_id FROM customer WHERE email = 'sarah.johnson@example.com'")
sarah_id = cur.fetchone()[0]

period = {"$switch": {"branches": [
    {"case": {"$lt": [{"$hour": "$ts"}, 6]},  "then": "night"},
    {"case": {"$lt": [{"$hour": "$ts"}, 12]}, "then": "morning"},
    {"case": {"$lt": [{"$hour": "$ts"}, 18]}, "then": "afternoon"}],
    "default": "evening"}}

thirty_days_ago = datetime.now() - timedelta(days=30)

pipeline = [
    {"$match": {"customer_id": sarah_id, "type": "search", "ts": {"$gte": thirty_days_ago}}},
    {"$addFields": {"term": {"$split": [{"$toLower": "$query"}, " "]}}},
    {"$unwind": "$term"},
    {"$group": {"_id": {"period": period, "term": "$term"}, "count": {"$sum": 1}}},
    {"$sort": {"count": -1}},
]
for row in mongo_db.events.aggregate(pipeline):
    print(row["_id"]["term"], row["_id"]["period"], row["count"])


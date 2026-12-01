import mysql.connector
from pymongo import MongoClient
import redis
from neo4j import GraphDatabase
from datetime import datetime, timedelta

mysql_db = mysql.connector.connect(host="127.0.0.1", user="root", password="password", database="ecommerce")
mongo_db = MongoClient("localhost", 27017)["ecommerce"]
'''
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
'''

'''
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
'''

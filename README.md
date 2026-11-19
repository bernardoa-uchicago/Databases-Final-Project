# E-Commerce Database Project

The backend of an e-commerce platform built with four databases. Each one does the job it is best at.

| Database | Version | What it stores                                                                                                                        |
| -------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| MySQL    | 8.0     | customers, addresses, payment methods (tokens only), items, variants and stock, sessions, carts, orders, payments, shipments, returns |
| MongoDB  | 7.0     | `item_spec` (attributes that are different for each category), `events` (views, searches, clicks, cart actions)                       |
| Redis    | 7.2     | live sessions, cart copies, stock counters, recently viewed items                                                                     |
| Neo4j    | 5.x     | customers, items, categories, PURCHASED / VIEWED / BOUGHT_WITH relationships                                                          |

All databases use the same IDs (`customer_id`, `item_id`, `variant_id`, `order_id`, `category_id`).
Sarah from the project story is **customer_id = 1**.

## Folder structure

```
schema/
  mysql_schema.sql      tables, primary/foreign/unique keys
  mysql_indexes.sql     extra indexes for the Part 2 tasks (add them after measuring "before")
  mongodb_setup.js      collections + validators
  mongodb_indexes.js    extra indexes for the Part 2 tasks
  redis_keys.md         key structure and commands
  neo4j_schema.cypher   graph model + constraints
generator/generate_data.py   creates the data files in data/
loaders/                     load_mysql.py, load_mongo.py, load_redis.py, load_neo4j.py, load_all.py
checks/verify_data.py        checks volumes, foreign keys and Sarah's history before loading
config.py                    connection settings (or use environment variables)
docker-compose.yml           optional: starts all four databases
```

## 1. Start the databases

**Option A, Docker (easiest):**

```
docker compose up -d
```

**Option B, local installs:** install MySQL 8.0, MongoDB 7.0, Redis 7.2 and Neo4j 5, start them, and
use your existing MySQL password when prompted by the loader (default user: `root`).
Neo4j defaults to `neo4j` / `password123`; change it in `config.py` or with `NEO4J_PASSWORD`.

## 2. Install the Python packages (Python 3.10+)

```
pip install -r requirements.txt
```

## 3. Generate the data

```
python generator/generate_data.py --out data
python checks/verify_data.py
```

This takes about 30 seconds and writes about 200 MB of CSV/JSONL files. Timestamps cover the
12 months before the moment you run it, so "past 30 days" and "past six months" always have data.
Use `--seed` for a different (but repeatable) dataset.

Typical volumes:

| Data                 | Rows                |
| -------------------- | ------------------- |
| customers            | 10,000              |
| items / variants     | 5,000 / ~25,000     |
| orders / order lines | ~100,000 / ~190,000 |
| carts / cart lines   | ~130,000 / ~250,000 |
| sessions             | ~250,000            |
| events (MongoDB)     | ~720,000            |
| returns              | ~5,500              |

## 4. Load the databases

```
python loaders/load_all.py
```

If `MYSQL_PASSWORD` is not set, the loader asks for the MySQL password in the terminal
without displaying what you type. This also works with `python loaders/load_mysql.py`
and its index options. For unattended runs, set `MYSQL_PASSWORD` in the environment.
For the Docker setup above, the MySQL password is `password`.

This loads everything **without** the extra task indexes, so you can measure the "before" runtimes.
Then add the indexes and measure again:

```
python loaders/load_mysql.py --indexes-only
python loaders/load_mongo.py --indexes-only
```

(or run `python loaders/load_all.py --with-indexes` to load everything with indexes from the start).
Loading takes a few minutes, mostly MySQL and Neo4j.

You can also load one store at a time: `python loaders/load_mysql.py`, `load_mongo.py`, `load_redis.py`, `load_neo4j.py`.

## 5. Quick check

```sql
-- MySQL
USE ecommerce;
SELECT COUNT(*) FROM orders;
SELECT * FROM orders WHERE customer_id = 1;
```

```
// MongoDB (mongosh)
use ecommerce
db.events.countDocuments()
db.item_spec.findOne({ item_id: 2 })
```

```
# Redis
HGETALL cart:1
LRANGE recent:1 0 4
```

```
// Neo4j (browser at http://localhost:7474)
MATCH (c:Customer {customer_id: 1})-[:PURCHASED]->(i:Item) RETURN c, i;
```

## Notes on names

Table names follow our final ERD. Small changes: `order` and `return` are called `orders` and `returns`
(reserved words in SQL), `password` is stored as `password_hash`, shipping `min`/`max` are `min_days`/`max_days`,
and `cart` has `last_device_type` (needed for Task 7). In `returns`, `refund` and `fee` are the totals of the
`return_item` lines (`amount` = refund amount, `fee` = restocking fee). In `orders`, `fee` is the shipping fee.

## AI use

The data generator and loaders were written with help from Claude (Anthropic). See the report for the citation.

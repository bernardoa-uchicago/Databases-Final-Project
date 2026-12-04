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

Docker publishes MySQL on host port `3307`, which is also the Python scripts' default.
For a fresh Docker setup, the MySQL `root` password is `password`. Enter it when the loader prompts you.

**Option B, local installs:** install MySQL 8.0, MongoDB 7.0, Redis 7.2 and Neo4j 5, start them, and
use your existing MySQL password when prompted by the loader (default user: `root`).
If your local MySQL uses port `3306`, run `export MYSQL_PORT=3306` before running the Python scripts or benchmark.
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

## 6. Test all 13 Part 2 tasks (Part 3 performance evaluation)

With all four databases already loaded, run:

```sh
./scripts/test_part3.sh
```

The script prompts for the MySQL password with hidden input unless `MYSQL_PASSWORD`
is set. It uses the other connection settings in `config.py`. Activate your Python
environment first, or set `PYTHON` to its interpreter path.

The runner checks the loaded dataset meets the required scale, then runs each task
three times and reports its median runtime against the two-second target. It fetches
the complete results, including cross-store queries and the application code that joins their results,
inside the timer. Connections, file writes, and execution-plan collection are
outside the timer.

The runner reads `queries/mysql_queries.sql` and `queries/neo4j_queries.cypher` when
it starts. Keep the SQL task labels (such as `-- Q13`) and one runnable Cypher
statement for Q12. Changes to those statements take effect on the next run.
Update the Python implementations in `benchmarks/run_part3.py` when MongoDB or
cross-store query logic in the Part 2 files changes.

Results go into a new timestamped directory under `benchmark-results/`:

- `report.md`: stores used, median runtimes in milliseconds, final status, and slow-task plan notes.
- `metadata.json`: dataset counts and fixed date cutoffs for this run.
- `baseline/summary.json`: all three timings and each median.
- `baseline/task_XX_results.json`: full output for each query.
- `baseline/task_XX_plans.json`: query text/parameters and MySQL `EXPLAIN FORMAT=JSON`,
  MongoDB `executionStats`, or Neo4j `PROFILE`. Redis has no execution plan; its
  commands and complexity are recorded instead.
- `baseline/indexes.json`: indexes present during measurement.

To measure before and after adding the project's optimization indexes:

```sh
./scripts/test_part3.sh --optimize
```

This adds missing indexes from the project (plus `cart(created_time)` for Task 11),
keeps them installed, and reruns all 13 tasks into an `optimized/` directory.
The optimized Q3 also asks Redis for more keys per SCAN call with `COUNT 1000`.
Baseline uses whatever indexes already exist; the runner never drops indexes,
reloads data, or claims an unindexed baseline if indexes were already installed.
Slow queries also get follow-up proposals; an index pass may not resolve every
slow aggregation or graph traversal. Inspect the saved plan evidence before
choosing further changes.

Use `--verify-data` to also run the existing checks on generated data files, and
`--output path/to/new-directory` to choose a results directory. Relative date windows
use the current time, so regenerate and reload stale data before evaluation.
The script exits with status 1 if a task fails, a plan cannot be collected, or a
final median exceeds two seconds; otherwise it exits with status 0.

## Notes on names

Table names follow our final ERD. Small changes: `order` and `return` are called `orders` and `returns`
(reserved words in SQL), `password` is stored as `password_hash`, shipping `min`/`max` are `min_days`/`max_days`,
and `cart` has `last_device_type` (needed for Task 7). In `returns`, `refund` and `fee` are the totals of the
`return_item` lines (`amount` = refund amount, `fee` = restocking fee). In `orders`, `fee` is the shipping fee.

## AI use

The data generator and loaders were written with help from Claude (Anthropic). See the report for the citation.

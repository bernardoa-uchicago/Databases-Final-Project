"""Part 2 queries and Part 3 measurements against the existing full databases."""
import argparse
import calendar
from datetime import datetime, timedelta, timezone
from getpass import getpass
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402


# Purchase statistics exclude cancelled orders. Task 8 still shows every order.
SQL = {
    7: """SELECT c.cart_id, c.customer_id, c.last_device_type,
           COALESCE(SUM(ci.quantity), 0) AS item_count,
           COALESCE(SUM(ci.quantity * ci.price), 0) AS total_amount
           FROM cart c LEFT JOIN cart_item ci ON ci.cart_id = c.cart_id
           WHERE c.status = 'active'
           GROUP BY c.cart_id ORDER BY c.cart_id""",
    8: """SELECT o.order_id, o.placed_at, o.status, i.item_id, i.name,
           v.variant_id, v.size, v.color, oi.quantity, oi.price,
           m.type AS payment_method, m.provider, m.last4,
           p.status AS payment_status, s.name AS shipping_option
           FROM orders o JOIN order_item oi ON oi.order_id = o.order_id
           JOIN item_variant v ON v.variant_id = oi.variant_id
           JOIN item i ON i.item_id = v.item_id
           LEFT JOIN payment p ON p.order_id = o.order_id
           LEFT JOIN method m ON m.method_id = p.method_id
           JOIN shipping s ON s.shipping_id = o.shipping_id
           WHERE o.customer_id = %s ORDER BY o.placed_at DESC, o.order_id, oi.order_item_id""",
    9: """SELECT r.return_id, o.order_id, i.item_id, i.name, v.variant_id,
           v.size, v.color, ri.quantity, r.resolution, r.status,
           ri.amount AS refund_amount, ri.fee AS restocking_fee, ri.exchange_variant_id
           FROM orders o JOIN returns r ON r.order_id = o.order_id
           JOIN return_item ri ON ri.return_id = r.return_id
           JOIN order_item oi ON oi.order_item_id = ri.order_item_id
           JOIN item_variant v ON v.variant_id = oi.variant_id
           JOIN item i ON i.item_id = v.item_id
           WHERE o.customer_id = %s ORDER BY r.created_time DESC, ri.return_item_id""",
    10: """WITH purchases AS (
           SELECT placed_at, LAG(placed_at) OVER (ORDER BY placed_at, order_id) AS previous
           FROM orders WHERE customer_id = %s AND status <> 'cancelled')
           SELECT AVG(TIMESTAMPDIFF(SECOND, previous, placed_at)) / 86400.0 AS average_days
           FROM purchases WHERE previous IS NOT NULL""",
    11: """SELECT COUNT(*) AS recent_carts,
           COALESCE(SUM(o.order_id IS NULL), 0) AS never_converted,
           100.0 * SUM(o.order_id IS NULL) / NULLIF(COUNT(*), 0) AS percentage
           FROM cart c LEFT JOIN orders o ON o.cart_id = c.cart_id
           WHERE c.created_time >= %s AND c.created_time <= %s""",
    13: """SELECT c.customer_id, c.first_name, c.last_name,
           TIMESTAMPDIFF(DAY, MAX(o.placed_at), %s) AS days_since_last_purchase,
           COUNT(o.order_id) AS total_orders
           FROM customer c LEFT JOIN orders o
             ON o.customer_id = c.customer_id AND o.status <> 'cancelled'
           GROUP BY c.customer_id ORDER BY c.customer_id""",
}

# Count distinct orders, avoiding double counting an order containing two headphones.
CYPHER_12 = """MATCH (:Category {name: 'headphones'})<-[:IN_CATEGORY]-(h:Item)
    <-[hp:PURCHASED]-(c:Customer)-[p:PURCHASED]->(other:Item)
    WHERE hp.order_id = p.order_id AND other <> h
    RETURN other.item_id AS item_id, other.name AS name,
           count(DISTINCT p.order_id) AS orders_together
    ORDER BY orders_together DESC, item_id LIMIT 3"""

TITLES = {
    1: 'Fashion products and attributes', 2: "Sarah's five most recent distinct products",
    3: 'Low-stock variants (Redis + MySQL)', 4: 'Fashion in blue or size L',
    5: 'Product page views', 6: "Sarah's search frequency and time of day",
    7: 'Active carts', 8: "Sarah's orders", 9: "Sarah's returns",
    10: 'Average days between purchases', 11: 'Unconverted recent carts',
    12: 'Top three products bought with headphones', 13: 'Purchase recency and order count',
}
RECOMMENDATIONS = {
    1: 'Index item_spec.department; inspect MongoDB documents examined.',
    2: 'Index events(customer_id, type, ts descending); inspect the grouping and sort.',
    3: 'SCAN and MGET visit every stock key. Maintain a stock sorted set on writes and query scores below 5; batch SQL lookups.',
    4: 'Index item_spec.department; consider separate compound multikey indexes for colors and sizes.',
    5: 'Aggregation counts all view events. Maintain per-product view counters on event ingestion.',
    6: 'Index events(customer_id, type, ts descending); inspect matching documents and grouping.',
    7: 'Index cart.status; inspect cart_item lookups; maintain cart totals on writes if aggregation dominates.',
    8: 'Index orders(customer_id, placed_at); inspect join fanout and sorting.',
    9: 'Inspect orders customer lookup and foreign-key joins to returned lines.',
    10: 'Index orders(customer_id, placed_at); inspect the window sort.',
    11: 'Index cart.created_time; orders.cart_id already has a unique index.',
    12: 'PROFILE the graph traversal; consider precomputed co-order counts, preserving distinct-order semantics.',
    13: 'The result includes every user. Consider maintained per-customer order summaries if aggregation dominates.',
}


def write_json(path, value):
    path.write_text(json.dumps(value, default=str, indent=2) + '\n')


def plan_observations(plans):
    """Extract evidence, leaving the full plans available for diagnosis."""
    observations = set()

    def visit(value):
        if isinstance(value, dict):
            if value.get('stage') == 'COLLSCAN':
                observations.add('MongoDB plan contains a collection scan.')
            if value.get('access_type') == 'ALL':
                observations.add('MySQL plan contains a full table scan.')
            for key in ('totalDocsExamined', 'totalKeysExamined', 'executionTimeMillis'):
                if key in value:
                    observations.add(f'MongoDB {key}: {value[key]}.')
            if value.get('using_filesort'):
                observations.add('MySQL plan uses filesort.')
            for child in value.values():
                visit(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                visit(child)

    visit(plans)
    return sorted(observations)


class Runner:
    def __init__(self, args):
        import mysql.connector
        from pymongo import MongoClient
        import redis
        from neo4j import GraphDatabase

        settings = config.MYSQL.copy()
        if settings['password'] is None:
            settings['password'] = getpass(f"MySQL password for {settings['user']}: ")
        self.sql = mysql.connector.connect(**settings, database=config.MYSQL_DB,
                                           connection_timeout=10, autocommit=True)
        self.mongo_client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=10000)
        self.mongo = self.mongo_client[config.MONGO_DB]
        self.redis = redis.Redis(**config.REDIS, decode_responses=True,
                                 socket_connect_timeout=10, socket_timeout=30)
        self.graph = GraphDatabase.driver(config.NEO4J_URI,
                    auth=(config.NEO4J_USER, config.NEO4J_PASSWORD), connection_timeout=10)
        self.sarah = args.sarah_id
        # Generated timestamps are naive local wall-clock values; Mongo loader stores
        # these same values as BSON UTC. Match that existing convention across stores.
        self.now = datetime.now().replace(microsecond=0)
        month = (self.now.month - 7) % 12 + 1
        year = self.now.year - (1 if self.now.month <= 6 else 0)
        self.six_months = self.now.replace(year=year, month=month,
                            day=min(self.now.day, calendar.monthrange(year, month)[1]))
        self.month_ago = self.now - timedelta(days=30)
        self.calls = []

    def close(self):
        for resource in (self.sql, self.mongo_client, self.redis, self.graph):
            resource.close()

    def query(self, sql, params=()):
        self.calls.append({'store': 'mysql', 'query': sql, 'parameters': params})
        with self.sql.cursor(dictionary=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

    def aggregate(self, collection, pipeline):
        self.calls.append({'store': 'mongodb', 'collection': collection, 'pipeline': pipeline})
        return list(self.mongo[collection].aggregate(pipeline, allowDiskUse=True))

    def preflight(self):
        self.mongo_client.admin.command('ping')
        self.redis.ping()
        self.graph.verify_connectivity()
        counts = {table: self.query(f'SELECT COUNT(*) AS n FROM {table}')[0]['n']
                  for table in ('customer', 'item', 'orders', 'item_variant')}
        counts['events'] = self.mongo.events.count_documents({})
        counts['item_spec'] = self.mongo.item_spec.count_documents({})
        for name, minimum in [('customer', 10000), ('item', 5000), ('orders', 100000), ('events', 500000)]:
            if counts[name] < minimum:
                raise ValueError(f'Full dataset required: {name} has {counts[name]}, needs {minimum}')
        if counts['item_spec'] != counts['item']:
            raise ValueError('MongoDB item_spec count does not match MySQL item count')
        sarah = self.query('SELECT first_name FROM customer WHERE customer_id = %s', (self.sarah,))
        if not sarah or sarah[0]['first_name'] != 'Sarah':
            raise ValueError('--sarah-id must identify the generated Sarah customer')
        counts['redis_stock_keys'] = sum(1 for _ in self.redis.scan_iter('stock:*', count=1000))
        if counts['redis_stock_keys'] != counts['item_variant']:
            raise ValueError('Redis stock key count differs from MySQL variants; run the Redis loader')
        with self.graph.session() as session:
            counts['graph_items'] = session.run('MATCH (i:Item) RETURN count(i) AS n').single()['n']
        if counts['graph_items'] != counts['item']:
            raise ValueError('Neo4j item count differs from MySQL; run the graph loader')
        return counts

    def task(self, number):
        if number in SQL:
            params = {8: (self.sarah,), 9: (self.sarah,), 10: (self.sarah,),
                      11: (self.month_ago, self.now), 13: (self.now,)}.get(number, ())
            return self.query(SQL[number], params)
        if number in (1, 4):
            match = {'department': 'fashion'}
            if number == 4:
                match['$or'] = [{'available_colors': {'$regex': r'\bblue\b', '$options': 'i'}},
                                {'available_sizes': 'L'}]
            return self.aggregate('item_spec', [{'$match': match}, {'$project': {'_id': 0}},
                                                {'$sort': {'item_id': 1}}])
        if number == 2:
            return self.aggregate('events', [
                {'$match': {'customer_id': self.sarah, 'type': 'view',
                            'ts': {'$gte': self.six_months, '$lte': self.now}}},
                {'$group': {'_id': '$item_id', 'last_viewed_at': {'$max': '$ts'}}},
                {'$sort': {'last_viewed_at': -1, '_id': 1}}, {'$limit': 5},
                {'$lookup': {'from': 'item_spec', 'localField': '_id',
                             'foreignField': 'item_id', 'as': 'product'}},
                {'$project': {'_id': 0, 'item_id': '$_id', 'last_viewed_at': 1,
                              'name': {'$arrayElemAt': ['$product.name', 0]}}}])
        if number == 3:
            self.calls.append({'store': 'redis', 'commands': [
                'SCAN cursor MATCH stock:* COUNT 1000 (until cursor 0)',
                'MGET <each batch of up to 1000 keys>',
                'Application filters stock < 5, then joins MySQL variant/product details'],
                'plan': 'Redis does not provide EXPLAIN; SCAN is O(N), MGET is O(batch size).'})
            low = {}
            batch = []

            def consume():
                for key, value in zip(batch, self.redis.mget(batch)):
                    if value is None:
                        raise ValueError(f'Missing stock value: {key}')
                    if int(value) < 5:
                        low[int(key.split(':')[1])] = int(value)

            for key in self.redis.scan_iter('stock:*', count=1000):
                batch.append(key)
                if len(batch) == 1000:
                    consume()
                    batch.clear()
            if batch:
                consume()
            rows = []
            ids = sorted(low)
            for start in range(0, len(ids), 1000):
                chunk = ids[start:start + 1000]
                rows.extend(self.query('SELECT v.variant_id, v.item_id, i.name, v.sku, v.size, v.color '
                    'FROM item_variant v JOIN item i ON i.item_id = v.item_id '
                    f"WHERE v.variant_id IN ({','.join(['%s'] * len(chunk))}) ORDER BY v.variant_id", chunk))
            if len(rows) != len(low):
                raise ValueError('Redis variant IDs do not all exist in MySQL')
            return [dict(row, stock_quantity=low[row['variant_id']]) for row in rows]
        if number == 5:
            return self.aggregate('events', [{'$match': {'type': 'view'}},
                {'$group': {'_id': '$item_id', 'views': {'$sum': 1}}},
                # Include pages with zero views without a separate query per item.
                {'$unionWith': {'coll': 'item_spec', 'pipeline': [
                    {'$project': {'_id': '$item_id', 'views': {'$literal': 0}}}]}},
                {'$group': {'_id': '$_id', 'views': {'$max': '$views'}}},
                {'$sort': {'views': -1, '_id': 1}},
                {'$project': {'_id': 0, 'item_id': '$_id', 'views': 1}}])
        if number == 6:
            hour = {'$hour': '$ts'}
            period = {'$switch': {'branches': [
                {'case': {'$lt': [hour, 6]}, 'then': 'night'},
                {'case': {'$lt': [hour, 12]}, 'then': 'morning'},
                {'case': {'$lt': [hour, 18]}, 'then': 'afternoon'}], 'default': 'evening'}}
            return self.aggregate('events', [
                {'$match': {'customer_id': self.sarah, 'type': 'search',
                            'ts': {'$gte': self.month_ago, '$lte': self.now}}},
                {'$group': {'_id': {'term': '$query', 'period': period}, 'frequency': {'$sum': 1}}},
                {'$group': {'_id': '$_id.term', 'frequency': {'$sum': '$frequency'},
                            'periods': {'$push': {'k': '$_id.period', 'v': '$frequency'}}}},
                {'$project': {'_id': 0, 'term': '$_id', 'frequency': 1,
                    'time_of_day': {'$mergeObjects': [
                        {'night': 0, 'morning': 0, 'afternoon': 0, 'evening': 0},
                        {'$arrayToObject': '$periods'}]}}},
                {'$sort': {'frequency': -1, 'term': 1}}])
        if number == 12:
            self.calls.append({'store': 'neo4j', 'query': CYPHER_12})
            with self.graph.session() as session:
                return [record.data() for record in session.run(CYPHER_12)]
        raise ValueError(f'Unknown task {number}')

    def plans(self, calls):
        plans = []
        for call in calls:
            entry = dict(call)
            try:
                if call['store'] == 'mysql':
                    with self.sql.cursor(dictionary=True) as cursor:
                        cursor.execute('EXPLAIN FORMAT=JSON ' + call['query'], call['parameters'])
                        entry['plan'] = json.loads(cursor.fetchone()['EXPLAIN'])
                elif call['store'] == 'mongodb':
                    entry['plan'] = self.mongo.command('explain', {
                        'aggregate': call['collection'], 'pipeline': call['pipeline'],
                        'cursor': {}, 'allowDiskUse': True}, verbosity='executionStats')
                elif call['store'] == 'neo4j':
                    with self.graph.session() as session:
                        entry['plan'] = session.run('PROFILE ' + call['query']).consume().profile
            except Exception as exc:
                entry['plan_error'] = str(exc)
            plans.append(entry)
        return plans

    def indexes(self):
        sql = {table: self.query(f'SHOW INDEX FROM {table}') for table in
               ('item_variant', 'orders', 'cart', 'order_item')}
        mongo = {name: list(self.mongo[name].list_indexes()) for name in ('item_spec', 'events')}
        return {'mysql': sql, 'mongodb': mongo}

    def optimize(self):
        # Existing project indexes plus a date-leading index for Task 11.
        import re
        source = (ROOT / 'schema/mysql_indexes.sql').read_text()
        definitions = re.findall(r'CREATE INDEX (\w+) ON (\w+) \(([^)]+)\)', source)
        definitions.append(('idx_cart_created', 'cart', 'created_time'))
        for name, table, columns in definitions:
            existing = self.query(f'SHOW INDEX FROM {table}')
            if name not in {row['Key_name'] for row in existing}:
                with self.sql.cursor() as cursor:
                    cursor.execute(f'CREATE INDEX {name} ON {table} ({columns})')
        self.mongo.item_spec.create_index([('department', 1)])
        self.mongo.events.create_index([('customer_id', 1), ('type', 1), ('ts', -1)])
        self.mongo.events.create_index([('type', 1), ('item_id', 1)])


def measure(runner, directory):
    directory.mkdir(parents=True)
    write_json(directory / 'indexes.json', runner.indexes())
    summary = []
    for number, title in TITLES.items():
        print(f'Task {number:2}: {title}', flush=True)
        row = {'task': number, 'title': title}
        try:
            durations = []
            for run in range(3):
                runner.calls = []
                start = time.perf_counter()
                result = runner.task(number)
                durations.append(time.perf_counter() - start)
                if run == 0:
                    calls = runner.calls
            # File writes and diagnostic plans are outside query timing. All returned
            # rows and application joins/filtering above are inside the timer.
            median = statistics.median(durations)
            row.update(runs_seconds=durations, median_seconds=median,
                       rows=len(result), status='PASS' if median <= 2 else 'SLOW',
                       recommendation=RECOMMENDATIONS[number])
            serialized = json.dumps(result, default=str, sort_keys=True)
            row['result_sha256'] = hashlib.sha256(serialized.encode()).hexdigest()
            write_json(directory / f'task_{number:02}_results.json', result)
            plans = runner.plans(calls)
            write_json(directory / f'task_{number:02}_plans.json', plans)
            row['plan_observations'] = plan_observations(plans)
            if any('plan_error' in plan for plan in plans):
                row['status'] = 'PLAN_ERROR'
            print(f"  {median:.4f}s median, {len(result)} rows, {row['status']}", flush=True)
        except Exception as exc:
            row.update(status='ERROR', error=str(exc))
            print(f'  ERROR: {exc}', flush=True)
        summary.append(row)
        write_json(directory / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='New results directory (must not exist)')
    parser.add_argument('--optimize', action='store_true',
                        help='After baseline, add project indexes and rerun all 13 tasks; keeps indexes')
    parser.add_argument('--verify-data', action='store_true', help='Also run the existing generated-file checks')
    parser.add_argument('--sarah-id', type=int, default=1)
    args = parser.parse_args()
    if args.verify_data:
        subprocess.run([sys.executable, str(ROOT / 'checks/verify_data.py')], cwd=ROOT, check=True)
    output = args.output or ROOT / 'benchmark-results' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    output.mkdir(parents=True, exist_ok=False)
    runner = None
    try:
        runner = Runner(args)
        counts = runner.preflight()
        write_json(output / 'metadata.json', {
            'run_at_utc': datetime.now(timezone.utc), 'query_as_of': runner.now,
            'six_month_cutoff': runner.six_months, 'counts': counts, 'runs_per_task': 3,
            'sarah_id': runner.sarah, 'threshold_seconds': 2,
            'timestamp_convention': 'Naive generator wall-clock values; same convention as existing loaders',
            'timing': 'Client wall time including full fetch and application combination; connections reused; no warmup',
        })
        print(f'Full dataset: {counts}\nResults: {output}', flush=True)
        phases = {'baseline': measure(runner, output / 'baseline')}
        if args.optimize:
            print('Adding indexes (existing indexes are retained), then measuring again.', flush=True)
            runner.optimize()
            phases['optimized'] = measure(runner, output / 'optimized')
        lines = ['# Part 3 performance results', '',
                 'Seconds are the median of three complete fetches, including application work.',
                 'Plans and full query results are in each phase directory. Baseline uses existing indexes.', '',
                 '| Task | Baseline (s) | After indexes (s) | Final status |',
                 '| --- | ---: | ---: | --- |']
        final = list(phases.values())[-1]
        for before, after in zip(phases['baseline'], final):
            fmt = lambda row: f"{row['median_seconds']:.6f}" if 'median_seconds' in row else 'error'
            lines.append(f"| {before['task']} | {fmt(before)} | {fmt(after) if args.optimize else '—'} | {after['status']} |")
        lines += ['', '## Slow tasks and follow-up', '']
        for phase, rows in phases.items():
            for row in rows:
                if row['status'] != 'PASS':
                    lines.append(f"- {phase}, task {row['task']}: {row.get('error', row.get('recommendation'))} "
                                 f"See `{phase}/task_{row['task']:02}_plans.json` for measured plan evidence.")
                    for observation in row.get('plan_observations', []):
                        lines.append(f"  - {observation}")
        lines += ['', '## Interpretation', '',
            '- Task 2 returns distinct products by their latest view; Task 5 includes pages with zero views.',
            '- Task 7 counts units and uses saved cart-line prices; Task 11 treats any linked order as conversion.',
            '- Tasks 10, 12 and 13 exclude cancelled orders; users with no purchase have null recency.',
            '- Task 12 counts each co-order once, even if it contains multiple headphones products.',
            '- Index changes can leave aggregation or transfer costs above two seconds; follow-up suggestions are proposals, not claimed fixes.',
            '- Run against idle databases for repeatable measurements; cached pages may benefit later runs.',
            '- Counts check loaded scale, not full data correctness. Use --verify-data to check generated files too.',
            '- Relative dates use the current run time; regenerate/reload stale data if recent windows are empty.', '']
        (output / 'report.md').write_text('\n'.join(lines))
        print(f"Report: {output / 'report.md'}", flush=True)
        return 0 if all(row['status'] == 'PASS' for row in final) else 1
    except Exception as exc:
        write_json(output / 'error.json', {'error': str(exc)})
        print(f'Benchmark stopped: {exc}\nDetails: {output}', file=sys.stderr)
        return 1
    finally:
        if runner is not None:
            runner.close()


if __name__ == '__main__':
    sys.exit(main())

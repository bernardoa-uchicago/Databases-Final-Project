"""Part 2 queries and Part 3 measurements against the existing full databases."""
import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402


# Run the submitted SQL and Cypher directly from Part 2. Python driver
# equivalents for the MongoDB shell and cross-store tasks are in Runner.task.
query_dir = ROOT / 'queries'
sql_sections = re.split(r'^-- Q(\d+)[ \t]*$', (query_dir / 'mysql_queries.sql').read_text(),
                        flags=re.MULTILINE)
SQL = {int(number): statement.strip().removesuffix(';')
       for number, statement in zip(sql_sections[1::2], sql_sections[2::2])}
CYPHER_12 = (query_dir / 'neo4j_queries.cypher').read_text().strip().removesuffix(';')
SARAH_EMAIL_LITERAL = "'sarah.johnson@example.com'"
FASHION_FIELDS = {'_id': 0, 'item_id': 1, 'name': 1, 'attributes': 1,
                  'available_sizes': 1, 'available_colors': 1}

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
    3: 'SCAN and MGET visit every stock key. Maintain a stock sorted set on writes and query scores below 5; batch Redis and SQL lookups if needed.',
    4: 'Index item_spec.department; consider separate compound multikey indexes for colors and sizes.',
    5: 'Aggregation counts all view events. Maintain per-product view counters on event ingestion.',
    6: 'Index events(customer_id, type, ts descending); inspect matching documents and grouping.',
    7: 'Index cart.status; inspect cart_item lookups; maintain cart totals on writes if aggregation dominates.',
    8: 'Index orders(customer_id, placed_at); inspect join fanout and sorting.',
    9: 'Inspect orders customer lookup and foreign-key joins to returned lines.',
    10: 'Index orders(customer_id, placed_at); inspect the window sort.',
    11: 'Index cart.created_time; orders.cart_id already has a unique index.',
    12: 'PROFILE the graph traversal; consider precomputed co-order counts, preserving distinct-order semantics.',
    13: 'Consider maintained per-customer order summaries if aggregation dominates.',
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
    stock_scan_count = None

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
        self.six_months = self.now - timedelta(days=183)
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

    def sarah_customer_id(self):
        rows = self.query('SELECT customer_id FROM customer WHERE email = %s', (self.sarah_email,))
        return rows[0]['customer_id']

    def find(self, collection, filters, projection):
        self.calls.append({'store': 'mongodb', 'collection': collection,
                           'filter': filters, 'projection': projection})
        return list(self.mongo[collection].find(filters, projection))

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
        sarah = self.query('SELECT first_name, email FROM customer WHERE customer_id = %s', (self.sarah,))
        if not sarah or sarah[0]['first_name'] != 'Sarah':
            raise ValueError('--sarah-id must identify the generated Sarah customer')
        self.sarah_email = sarah[0]['email']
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
            statement = SQL[number]
            if SARAH_EMAIL_LITERAL in statement:
                return self.query(statement.replace(SARAH_EMAIL_LITERAL, '%s'), (self.sarah_email,))
            return self.query(statement)
        if number in (1, 4):
            filters = {'department': 'fashion'}
            if number == 4:
                filters['$or'] = [{'available_sizes': 'L'}, {'available_colors': {'$regex': 'blue', '$options': 'i'}}]
            return self.find('item_spec', filters, FASHION_FIELDS)
        if number == 2:
            sarah_id = self.sarah_customer_id()
            rows = self.aggregate('events', [
                {'$match': {'customer_id': sarah_id, 'type': 'view', 'ts': {'$gte': self.six_months}}},
                {'$sort': {'ts': -1}},
                {'$group': {'_id': '$item_id', 'last_viewed': {'$first': '$ts'}}},
                {'$sort': {'last_viewed': -1}},
                {'$limit': 5},
                {'$lookup': {'from': 'item_spec', 'localField': '_id',
                             'foreignField': 'item_id', 'as': 'item'}},
            ])
            return [{'last_viewed': row['last_viewed'], 'item_id': row['_id'],
                     'name': row['item'][0]['name']} for row in rows]
        if number == 3:
            count_hint = f' COUNT {self.stock_scan_count}' if self.stock_scan_count else ''
            self.calls.append({'store': 'redis', 'commands': [
                f'SCAN cursor MATCH stock:*{count_hint} (until cursor 0)',
                'MGET <all stock keys, if any>',
                'Application filters stock < 5, then joins MySQL variant/product details'],
                'plan': 'Redis does not provide EXPLAIN. A complete SCAN is O(N) and MGET is O(keys requested).'})
            keys = list(self.redis.scan_iter(match='stock:*', count=self.stock_scan_count))
            if not keys:
                return []
            low = {}
            for key, value in zip(keys, self.redis.mget(keys)):
                if value is None:
                    raise ValueError(f'Missing stock value: {key}')
                stock = int(value)
                if stock < 5:
                    low[int(key.split(':')[1])] = stock
            if not low:
                return []
            ids = list(low)
            placeholders = ','.join(['%s'] * len(ids))
            rows = self.query(
                'SELECT item_variant.variant_id, item.name, item_variant.size, item_variant.color '
                'FROM item_variant JOIN item ON item.item_id = item_variant.item_id '
                f'WHERE item_variant.variant_id IN ({placeholders})', ids)
            return [dict(row, stock_quantity=low[row['variant_id']]) for row in rows]
        if number == 5:
            return self.aggregate('events', [
                {'$match': {'type': 'view'}},
                {'$group': {'_id': '$item_id', 'views': {'$sum': 1}}},
                {'$sort': {'views': -1}},
                {'$lookup': {'from': 'item_spec', 'localField': '_id',
                             'foreignField': 'item_id', 'as': 'item'}},
                {'$project': {'_id': 0, 'item.name': 1, 'views': 1}},
            ])
        if number == 6:
            sarah_id = self.sarah_customer_id()
            hour = {'$hour': '$ts'}
            period = {'$switch': {'branches': [
                {'case': {'$lt': [hour, 6]}, 'then': 'night'},
                {'case': {'$lt': [hour, 12]}, 'then': 'morning'},
                {'case': {'$lt': [hour, 18]}, 'then': 'afternoon'}], 'default': 'evening'}}
            rows = self.aggregate('events', [
                {'$match': {'customer_id': sarah_id, 'type': 'search', 'ts': {'$gte': self.month_ago}}},
                {'$addFields': {'term': {'$split': [{'$toLower': '$query'}, ' ']}}},
                {'$unwind': '$term'},
                {'$group': {'_id': {'period': period, 'term': '$term'}, 'count': {'$sum': 1}}},
                {'$sort': {'count': -1}},
            ])
            return [dict(row['_id'], count=row['count']) for row in rows]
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
                    if 'pipeline' in call:
                        command = {'aggregate': call['collection'], 'pipeline': call['pipeline'],
                                   'cursor': {}, 'allowDiskUse': True}
                    else:
                        command = {'find': call['collection'], 'filter': call['filter'],
                                   'projection': call['projection']}
                    entry['plan'] = self.mongo.command('explain', command, verbosity='executionStats')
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
        # Fetch more keys per Redis round trip while still completing the same scan.
        self.stock_scan_count = 1000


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
                       rows=len(result), stores=list(dict.fromkeys(call['store'] for call in calls)),
                       status='PASS' if median <= 2 else 'SLOW',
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
                        help='After baseline, add project indexes, increase Q3 SCAN COUNT, and rerun all tasks')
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
            'six_month_cutoff': runner.six_months, 'search_cutoff': runner.month_ago,
            'counts': counts, 'runs_per_task': 3,
            'sarah_id': runner.sarah, 'threshold_seconds': 2,
            'timestamp_convention': 'Naive generator wall-clock values; same convention as existing loaders',
            'timing': 'Client wall time including full fetch and application combination; connections reused; no warmup',
        })
        print(f'Full dataset: {counts}\nResults: {output}', flush=True)
        phases = {'baseline': measure(runner, output / 'baseline')}
        if args.optimize:
            print('Adding indexes and increasing the Q3 Redis SCAN count, then measuring again.', flush=True)
            runner.optimize()
            phases['optimized'] = measure(runner, output / 'optimized')
        lines = ['# Part 3 performance results', '',
                 'Times are the median of three complete fetches, including application work.',
                 'Plans and full query results are in each phase directory. Baseline uses existing indexes.', '',
                 '| Task | Store(s) | Baseline (ms) | Optimized (ms) | Final status |',
                 '| --- | --- | ---: | ---: | --- |']
        final = list(phases.values())[-1]
        formats = {'mysql': 'MySQL', 'mongodb': 'MongoDB', 'redis': 'Redis', 'neo4j': 'Neo4j'}
        for before, after in zip(phases['baseline'], final):
            before_ms = f"{before['median_seconds'] * 1000:.3f}" if 'median_seconds' in before else 'error'
            after_ms = '—'
            if args.optimize:
                after_ms = f"{after['median_seconds'] * 1000:.3f}" if 'median_seconds' in after else 'error'
            stores = ' + '.join(formats[store] for store in after.get('stores', before.get('stores', [])))
            lines.append(f"| {before['task']} | {stores} | {before_ms} | {after_ms} | {after['status']} |")
        lines += ['', '## Slow tasks and follow-up', '']
        for phase, rows in phases.items():
            for row in rows:
                if row['status'] != 'PASS':
                    lines.append(f"- {phase}, task {row['task']}: {row.get('error', row.get('recommendation'))} "
                                 f"See `{phase}/task_{row['task']:02}_plans.json` for measured plan evidence.")
                    for observation in row.get('plan_observations', []):
                        lines.append(f"  - {observation}")
        lines += ['', '## Interpretation', '',
            '- The optimized phase adds indexes and uses Redis SCAN COUNT 1000 for Q3.',
            '- The plan files record the statements, pipelines, or commands executed for each task.',
            '- PASS means the median was at most 2,000 ms and the required plans were collected.',
            '- Optimizations can leave aggregation or transfer costs above two seconds; follow-up suggestions are proposals, not claimed fixes.',
            '- Run against idle databases for repeatable measurements; cached pages may benefit later runs.',
            '- Counts check loaded scale, not full data correctness. Use --verify-data to check generated files too.',
            '- MongoDB uses cutoffs captured at run start. SQL statements that call NOW() use the MySQL server clock.', '']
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

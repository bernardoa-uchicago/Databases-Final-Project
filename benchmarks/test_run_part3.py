"""Database-free checks for timing, plan reporting, and the cross-store join.

Run: python3 -B -m unittest discover -s benchmarks -p 'test_*.py'
"""
from datetime import datetime
import json
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

import run_part3 as benchmark


class BenchmarkTests(unittest.TestCase):
    def test_redis_lookup_filters_and_joins_current_stock(self):
        runner = object.__new__(benchmark.Runner)
        runner.calls = []
        runner.redis = Mock()
        runner.stock_scan_count = 1000
        # SCAN can return duplicates. MySQL details must use Redis stock.
        keys = [f'stock:{n}' for n in range(2001)] + ['stock:0']
        runner.redis.scan_iter.return_value = iter(keys)
        runner.redis.mget.side_effect = lambda batch: [
            '4' if key in ('stock:0', 'stock:2000') else '5' for key in batch]
        runner.query = Mock(return_value=[{'variant_id': 0}, {'variant_id': 2000}])
        self.assertEqual(runner.task(3), [
            {'variant_id': 0, 'stock_quantity': 4}, {'variant_id': 2000, 'stock_quantity': 4}])
        runner.redis.scan_iter.assert_called_once_with(match='stock:*', count=1000)
        self.assertIn('COUNT 1000', runner.calls[0]['commands'][0])
        runner.redis.mget.assert_called_once_with(keys)
        self.assertEqual(runner.query.call_args.args[1], [0, 2000])

    def test_no_low_stock_skips_sql(self):
        runner = object.__new__(benchmark.Runner)
        runner.calls = []
        runner.redis = Mock()
        runner.redis.scan_iter.return_value = iter(['stock:1'])
        runner.redis.mget.return_value = ['5']
        runner.query = Mock()
        self.assertEqual(runner.task(3), [])
        runner.query.assert_not_called()

    def test_missing_redis_value_fails_instead_of_silently_underreporting(self):
        runner = object.__new__(benchmark.Runner)
        runner.calls = []
        runner.redis = Mock()
        runner.redis.scan_iter.return_value = iter(['stock:1'])
        runner.redis.mget.return_value = [None]
        with self.assertRaisesRegex(ValueError, 'Missing stock'):
            runner.task(3)

    def test_measure_uses_median_three_fetches_and_saves_plans(self):
        runner = Mock()
        runner.indexes.return_value = {}

        def fetch(task):
            runner.calls.append({'store': 'redis'})
            return [{'item_id': 1}]

        runner.task.side_effect = fetch
        runner.plans.return_value = [{'store': 'redis', 'plan': 'No EXPLAIN'}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'phase'
            with patch.dict(benchmark.TITLES, {1: 'example'}, clear=True), patch.object(
                    benchmark.time, 'perf_counter', side_effect=[0, 3, 10, 11, 20, 22]):
                rows = benchmark.measure(runner, path)
            self.assertEqual(runner.task.call_count, 3)
            self.assertEqual(rows[0]['runs_seconds'], [3, 1, 2])
            self.assertEqual(rows[0]['median_seconds'], 2)
            self.assertEqual(rows[0]['stores'], ['redis'])
            self.assertEqual(rows[0]['status'], 'PASS')
            self.assertTrue((path / 'task_01_plans.json').exists())
            self.assertEqual(json.loads((path / 'task_01_results.json').read_text()), [{'item_id': 1}])

    def test_measure_continues_after_task_error(self):
        runner = Mock()
        runner.indexes.return_value = {}
        runner.task.side_effect = [ValueError('query failed'), [], [], []]
        runner.plans.return_value = []
        with tempfile.TemporaryDirectory() as directory, patch.dict(
                benchmark.TITLES, {1: 'failing', 2: 'working'}, clear=True):
            rows = benchmark.measure(runner, Path(directory) / 'phase')
        self.assertEqual([row['status'] for row in rows], ['ERROR', 'PASS'])

    def test_plan_failure_is_not_a_successful_evaluation(self):
        runner = Mock()
        runner.indexes.return_value = {}
        runner.task.return_value = []
        runner.plans.return_value = [{'plan_error': 'not supported'}]
        with tempfile.TemporaryDirectory() as directory, patch.dict(
                benchmark.TITLES, {1: 'example'}, clear=True):
            rows = benchmark.measure(runner, Path(directory) / 'phase')
        self.assertEqual(rows[0]['status'], 'PLAN_ERROR')

    def test_blue_filter_matches_part2_regex(self):
        runner = object.__new__(benchmark.Runner)
        runner.find = Mock(return_value=[])
        runner.task(4)
        alternatives = runner.find.call_args.args[1]['$or']
        color_filter = alternatives[1]['available_colors']
        self.assertEqual(color_filter, {'$regex': 'blue', '$options': 'i'})
        pattern = re.compile(color_filter['$regex'], re.IGNORECASE)
        self.assertTrue(pattern.search('aqua blue'))
        self.assertTrue(pattern.search('navy blue'))
        self.assertTrue(pattern.search('Blue'))
        self.assertFalse(pattern.search('red'))
        self.assertEqual(alternatives[0], {'available_sizes': 'L'})

    def test_search_splits_terms_and_keeps_period_boundaries(self):
        runner = object.__new__(benchmark.Runner)
        runner.sarah_email = 'sarah.johnson@example.com'
        runner.month_ago = datetime(2026, 11, 19)
        runner.query = Mock(return_value=[{'customer_id': 1}])
        runner.aggregate = Mock(return_value=[{'_id': {'term': 'blue', 'period': 'night'}, 'count': 2}])
        self.assertEqual(runner.task(6), [{'term': 'blue', 'period': 'night', 'count': 2}])
        runner.query.assert_called_once_with(
            'SELECT customer_id FROM customer WHERE email = %s', (runner.sarah_email,))
        pipeline = runner.aggregate.call_args.args[1]
        self.assertEqual(pipeline[0]['$match']['customer_id'], 1)
        self.assertEqual(pipeline[1]['$addFields']['term'], {'$split': [{'$toLower': '$query'}, ' ']})
        self.assertEqual(pipeline[2], {'$unwind': '$term'})
        switch = pipeline[3]['$group']['_id']['period']['$switch']
        self.assertEqual([branch['case']['$lt'][1] for branch in switch['branches']], [6, 12, 18])
        self.assertEqual([branch['then'] for branch in switch['branches']], ['night', 'morning', 'afternoon'])
        self.assertEqual(switch['default'], 'evening')

    def test_mongo_find_collects_a_find_execution_plan(self):
        runner = object.__new__(benchmark.Runner)
        runner.calls = []
        collection = Mock()
        collection.find.return_value = [{'item_id': 1}]
        runner.mongo = MagicMock()
        runner.mongo.__getitem__.return_value = collection
        self.assertEqual(runner.task(1), [{'item_id': 1}])
        runner.plans(runner.calls)
        runner.mongo.command.assert_called_once_with('explain', {
            'find': 'item_spec', 'filter': {'department': 'fashion'},
            'projection': benchmark.FASHION_FIELDS}, verbosity='executionStats')


if __name__ == '__main__':
    unittest.main()

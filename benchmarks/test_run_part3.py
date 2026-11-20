"""Database-free checks for timing, plan reporting, and the cross-store join.

Run: python3 -B -m unittest discover -s benchmarks -p 'test_*.py'
"""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import run_part3 as benchmark


class BenchmarkTests(unittest.TestCase):
    def test_redis_batches_filter_and_join_current_stock(self):
        runner = object.__new__(benchmark.Runner)
        runner.calls = []
        runner.redis = Mock()
        # Exercise two complete batches and a remainder, including a duplicate
        # permitted by SCAN. MySQL details must use Redis's current stock.
        keys = [f'stock:{n}' for n in range(2001)] + ['stock:0']
        runner.redis.scan_iter.return_value = iter(keys)
        runner.redis.mget.side_effect = lambda batch: [
            '4' if key in ('stock:0', 'stock:2000') else '5' for key in batch]
        runner.query = Mock(return_value=[{'variant_id': 0}, {'variant_id': 2000}])
        self.assertEqual(runner.task(3), [
            {'variant_id': 0, 'stock_quantity': 4}, {'variant_id': 2000, 'stock_quantity': 4}])
        self.assertEqual(runner.redis.mget.call_count, 3)
        self.assertEqual(runner.query.call_args.args[1], [0, 2000])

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
        runner.calls = [{'store': 'redis'}]
        runner.indexes.return_value = {}
        runner.task.return_value = [{'item_id': 1}]
        runner.plans.return_value = [{'store': 'redis', 'plan': 'No EXPLAIN'}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'phase'
            with patch.dict(benchmark.TITLES, {1: 'example'}, clear=True), patch.object(
                    benchmark.time, 'perf_counter', side_effect=[0, 3, 10, 11, 20, 22]):
                rows = benchmark.measure(runner, path)
            self.assertEqual(runner.task.call_count, 3)
            self.assertEqual(rows[0]['runs_seconds'], [3, 1, 2])
            self.assertEqual(rows[0]['median_seconds'], 2)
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

    def test_blue_filter_matches_generator_shades(self):
        runner = object.__new__(benchmark.Runner)
        runner.aggregate = Mock(return_value=[])
        runner.task(4)
        alternatives = runner.aggregate.call_args.args[1][0]['$match']['$or']
        import re
        pattern = alternatives[0]['available_colors']['$regex']
        self.assertTrue(re.search(pattern, 'aqua blue'))
        self.assertTrue(re.search(pattern, 'navy blue'))
        self.assertFalse(re.search(pattern, 'red'))
        self.assertEqual(alternatives[1], {'available_sizes': 'L'})

    def test_search_period_boundaries(self):
        runner = object.__new__(benchmark.Runner)
        runner.sarah = 1
        runner.month_ago = runner.now = datetime(2026, 11, 19)
        runner.aggregate = Mock(return_value=[])
        runner.task(6)
        pipeline = runner.aggregate.call_args.args[1]
        switch = pipeline[1]['$group']['_id']['period']['$switch']
        self.assertEqual([branch['case']['$lt'][1] for branch in switch['branches']], [6, 12, 18])
        self.assertEqual([branch['then'] for branch in switch['branches']], ['night', 'morning', 'afternoon'])
        self.assertEqual(switch['default'], 'evening')


if __name__ == '__main__':
    unittest.main()

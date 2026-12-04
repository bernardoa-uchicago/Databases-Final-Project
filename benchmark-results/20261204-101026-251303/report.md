# Part 3 performance results

Times are the median of three complete fetches, including application work.
Plans and full query results are in each phase directory. Baseline uses existing indexes.

| Task | Store(s) | Baseline (ms) | Optimized (ms) | Final status |
| --- | --- | ---: | ---: | --- |
| 1 | MongoDB | 13.963 | 16.856 | PASS |
| 2 | MySQL + MongoDB | 218.825 | 2.920 | PASS |
| 3 | Redis + MySQL | 2021.128 | 188.441 | PASS |
| 4 | MongoDB | 11.212 | 17.779 | PASS |
| 5 | MongoDB | 401.752 | 659.578 | PASS |
| 6 | MySQL + MongoDB | 211.929 | 3.765 | PASS |
| 7 | MySQL | 54.666 | 86.729 | PASS |
| 8 | MySQL | 0.990 | 1.839 | PASS |
| 9 | MySQL | 0.696 | 1.740 | PASS |
| 10 | MySQL | 0.640 | 1.266 | PASS |
| 11 | MySQL | 31.256 | 9.983 | PASS |
| 12 | Neo4j | 693.764 | 703.641 | PASS |
| 13 | MySQL | 134.899 | 152.245 | PASS |

## Slow tasks and follow-up

- baseline, task 3: SCAN and MGET visit every stock key. Maintain a stock sorted set on writes and query scores below 5; batch Redis and SQL lookups if needed. See `baseline/task_03_plans.json` for measured plan evidence.

## Interpretation

- The optimized phase adds indexes and uses Redis SCAN COUNT 1000 for Q3.
- The plan files record the statements, pipelines, or commands executed for each task.
- PASS means the median was at most 2,000 ms and the required plans were collected.
- Optimizations can leave aggregation or transfer costs above two seconds; follow-up suggestions are proposals, not claimed fixes.
- Run against idle databases for repeatable measurements; cached pages may benefit later runs.
- Counts check loaded scale, not full data correctness. Use --verify-data to check generated files too.
- MongoDB uses cutoffs captured at run start. SQL statements that call NOW() use the MySQL server clock.

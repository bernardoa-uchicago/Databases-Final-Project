# Part 3 performance results

Times are the median of three complete fetches, including application work.
Plans and full query results are in each phase directory. Baseline uses existing indexes.

| Task | Store(s) | Baseline (ms) | After indexes (ms) | Final status |
| --- | --- | ---: | ---: | --- |
| 1 | MongoDB | 10.335 | 11.160 | PASS |
| 2 | MySQL + MongoDB | 179.208 | 3.960 | PASS |
| 3 | Redis + MySQL | 336.777 | 340.971 | PASS |
| 4 | MongoDB | 16.229 | 13.201 | PASS |
| 5 | MongoDB | 423.090 | 332.036 | PASS |
| 6 | MySQL + MongoDB | 179.468 | 2.371 | PASS |
| 7 | MySQL | 74.095 | 42.727 | PASS |
| 8 | MySQL | 1.014 | 0.863 | PASS |
| 9 | MySQL | 0.800 | 1.096 | PASS |
| 10 | MySQL | 0.821 | 0.655 | PASS |
| 11 | MySQL | 33.585 | 10.198 | PASS |
| 12 | Neo4j | 586.449 | 622.225 | PASS |
| 13 | MySQL | 168.089 | 142.418 | PASS |

## Slow tasks and follow-up


## Interpretation

- The plan files record the statements, pipelines, or commands executed for each task.
- PASS means the median was at most 2,000 ms and the required plans were collected.
- Index changes can leave aggregation or transfer costs above two seconds; follow-up suggestions are proposals, not claimed fixes.
- Run against idle databases for repeatable measurements; cached pages may benefit later runs.
- Counts check loaded scale, not full data correctness. Use --verify-data to check generated files too.
- MongoDB uses cutoffs captured at run start. SQL statements that call NOW() use the MySQL server clock.

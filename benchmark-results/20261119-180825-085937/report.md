# Part 3 performance results

Seconds are the median of three complete fetches, including application work.
Plans and full query results are in each phase directory. Baseline uses existing indexes.

| Task | Baseline (s) | After indexes (s) | Final status |
| --- | ---: | ---: | --- |
| 1 | 0.014297 | 0.011916 | PASS |
| 2 | 0.170893 | 0.001043 | PASS |
| 3 | 0.153977 | 0.118217 | PASS |
| 4 | 0.016432 | 0.013172 | PASS |
| 5 | 0.246724 | 0.179606 | PASS |
| 6 | 0.164606 | 0.000759 | PASS |
| 7 | 0.060100 | 0.062597 | PASS |
| 8 | 0.000395 | 0.000635 | PASS |
| 9 | 0.000254 | 0.000332 | PASS |
| 10 | 0.000302 | 0.000360 | PASS |
| 11 | 0.025033 | 0.013431 | PASS |
| 12 | 0.404576 | 0.377555 | PASS |
| 13 | 0.091544 | 0.095670 | PASS |

## Slow tasks and follow-up


## Interpretation

- Task 2 returns distinct products by their latest view; Task 5 includes pages with zero views.
- Task 7 counts units and uses saved cart-line prices; Task 11 treats any linked order as conversion.
- Tasks 10, 12 and 13 exclude cancelled orders; users with no purchase have null recency.
- Task 12 counts each co-order once, even if it contains multiple headphones products.
- Index changes can leave aggregation or transfer costs above two seconds; follow-up suggestions are proposals, not claimed fixes.
- Run against idle databases for repeatable measurements; cached pages may benefit later runs.
- Counts check loaded scale, not full data correctness. Use --verify-data to check generated files too.
- Relative dates use the current run time; regenerate/reload stale data if recent windows are empty.

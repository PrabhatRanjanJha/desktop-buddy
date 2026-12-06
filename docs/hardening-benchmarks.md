# Hardening Benchmarks

Ollama prompt caching was tested with two identical requests. The first took 10.395 s prompt evaluation and 21.203 s overall. The second took 149 ms prompt evaluation and 1.484 s overall, showing reuse of the identical prefix.

The fixed request was tested with `num_thread` values:

| Threads | Total seconds | Prompt tokens/s |
|---:|---:|---:|
| 6 | 25.531 | 38.31 |
| 8 | 21.297 | 47.28 |
| 10 | 19.375 | 56.36 |
| 12 | 20.469 | 52.99 |

The recommended default is 10. Set `BUDDY_NUM_THREAD` to override it.

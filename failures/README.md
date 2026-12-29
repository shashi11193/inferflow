# Failure detection and retry

From this directory, run `python3 -m unittest -v` and `python3 study.py`. Compare the output to [result.json](result.json).

Three seeds (17, 43, 101) each generate 900 requests. Every policy receives identical bursts, prompt lengths, transfer delays, independent worker outages and a correlated outage. Three prompt workers process eight tokens per tick. Five decode workers each generate one token per tick. Each tick represents one millisecond.

| Policy | Notice delay | P99 | Misses over 100 ticks | Processed tokens |
|---|---:|---:|---:|---:|
| Round-robin | 12 | 292 | 576 | 162,991 |
| Least remaining work | 12 | 143 | 216 | 162,962 |
| Least remaining work with early notice | 2 | 139 | 218 | 162,961 |

The gate requires at least 15% lower p99 and 20% fewer deadline misses with at most 5% extra work on every seed. Early notice passed against round-robin and failed against least remaining work. The table pools all seeds. When a baseline misses no deadlines, a relative improvement cannot be established.

A failure discards work on the interrupted stage. A finished prompt survives decode retries. Checks enforce exclusive ownership, exactly one completion and conservation of useful and discarded tokens. All policies completed every request. Output lengths are known to the load-aware policies in this experiment, unlike the historical replay. No batching, cache contention or heartbeat traffic costs are modeled.

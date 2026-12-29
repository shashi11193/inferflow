# InferFlow · Trace-driven inference scheduling

When does routing to a warm prefix cache justify waiting for a busy worker? This CPU-only simulator compares six policies on two historical workloads. The original failure-recovery experiment remains separate. These runs isolate scheduling under healthy capacity. They do not establish resilience under failure.

## Reproduce

From this directory with Python 3.12, no additional packages:

```sh
python3 -m unittest -v
python3 fetch.py
python3 benchmark.py > actual.json
diff -u results.json actual.json
```

The [Mooncake FAST'25 release](https://github.com/kvcache-ai/Mooncake/tree/60202e4c1fa26d75df25dc3536749461e2f1612c/FAST25-release) supplies the first 1,000 chronological conversation requests and first 1,000 tool-agent requests. The fetcher verifies normalized SHA-256 digests. Inputs remain local. Arrival times, lengths and remapped prefix IDs come from the traces. No prompts, models, GPUs or live API calls are needed.

## P99 end-to-end latency in simulated milliseconds

| Policy | Conversation | Tool-agent |
|---|---:|---:|
| Least outstanding, serial decode | 7202.60 | 9365.90 |
| Least outstanding, continuous batches | 7101.20 | 8661.75 |
| Predictive, continuous batches | 6218.20 | 5556.85 |
| Locality heuristic, continuous batches | 7202.60 | 8179.30 |
| Predictive with KV affinity, serial decode | 6471.85 | 6085.00 |
| Predictive with KV affinity, continuous batches | 6218.20 | 5610.55 |

Compared with least outstanding under equal batch capacity, the combined policy reduced p99 by 12.43% and 35.23%. **Prediction alone tied or beat the combined policy** on p99. The combined policy reused 4.123% and 29.037% of input tokens. Cache reuse alone is not a latency guarantee. See [all metrics](results.json) for time to first token, throughput and token accounting.

## Execution model

- Four paired prefill/decode lanes. Prefill takes 100 µs plus 50 µs per uncached token. Transfer takes 500 µs. The two stages overlap.
- Each lane has an LRU cache of 512 complete 512-token prefix blocks. Only contiguous matches with identical ancestry count. Prefill completion publishes blocks. All policies can reuse local KV. Only locality and KV-aware predictors use it during routing.
- The predictor estimates the larger of remaining prompt work and decode backlog, plus expected decode time. An exponential moving average initialized at 256 output tokens weights each newly completed length at 10%. The router never receives the pending request's actual output length. Waiting prompts are conservatively costed as uncached. The locality heuristic trades one outstanding request against one cached block.
- At every decode step, free slots admit queued requests FIFO up to eight, or one for serial policies. A step takes 1,800 µs plus 200 µs per active sequence and generates one token for each. Completion frees its slot. All requests must finish once and generated plus prefill accounting must balance.
- Report nearest-rank percentiles from arrival to completion. Throughput includes idle time. Mean batch is averaged over decode steps.

## Limits

The service curve, transfer delay and cache size are assumptions. Trace prefixes can overrepresent startup behavior. There is no measured GPU speedup, memory bandwidth model, decode KV allocation pressure or cross-lane migration. Validate with larger held-out windows and measured service curves before deployment. AI-assisted research prototype.

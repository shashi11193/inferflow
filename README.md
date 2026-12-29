# InferFlow

**Should an inference router wait for a warm cache or send the request to a shorter queue?**

InferFlow is a CPU-only simulator for comparing language model serving policies. It replays historical request patterns without loading a model. A second experiment tests how quickly a scheduler can recover when workers fail.

[Experiment design](METHODS.md) · [Trace results](results.json) · [Failure study](failures/README.md) · [Offline example](example.py)

## Try it locally

Use Python 3.12 from the repository root. No packages, credentials or GPU required.

```sh
python3 example.py
python3 -m unittest -v
(cd failures && python3 -m unittest -v && python3 study.py)
```

The example sends eight requests with overlapping prefixes through six policies. It reports simulated p99 latency, the share of prompt tokens served from cache and the largest active decode batch.

## Main result

Predicting queue completion time helped on both workloads. Adding cache affinity increased token reuse, but did not further reduce p99 latency.

| Policy | Conversation p99 | Tool-agent p99 |
|---|---:|---:|
| Least outstanding, continuous batching | 7,101 ms | 8,662 ms |
| Predictive, continuous batching | **6,218 ms** | **5,557 ms** |
| Predictive with cache affinity, continuous batching | **6,218 ms** | 5,611 ms |

These are modeled times for the first 1,000 requests in each [Mooncake FAST’25 trace](https://github.com/kvcache-ai/Mooncake/tree/60202e4c1fa26d75df25dc3536749461e2f1612c/FAST25-release). The inputs supply request times, lengths and anonymized prefix IDs. The simulator supplies service rates and hardware behavior. The results do not establish a GPU speedup.

## Reproduce all six policies

The following commands need network access for the first step only. The fetcher verifies the normalized inputs against pinned checksums. Raw traces are excluded from this repository.

```sh
python3 fetch.py
python3 benchmark.py > actual.json
diff -u results.json actual.json
```

An empty diff means all reported metrics match. Use the [methodology](METHODS.md) to inspect assumptions, including the effect of a fixed service curve.

## Follow one request

1. **Route.** The [scheduler](inferflow.py) compares four lanes. It estimates work from visible queues and completed output lengths. Future response lengths stay hidden from routing.
2. **Prefill.** Each lane looks up complete, contiguous prefix blocks in a local key-value cache. A block becomes reusable only after prefill completes.
3. **Decode.** A request joins the next available batch after transfer. Completed sequences free slots at each token step.
4. **Verify.** The simulator checks request completion, token accounting and drained queues. The [tests](test_inferflow.py) cover cache isolation, eviction, admission and timing.

## What happens during failures?

The [separate failure benchmark](failures/README.md) uses synthetic traces with retries. Faster failure detection beat round-robin but missed two more deadlines than load-aware routing across 2,700 requests. The two experiments use different service models. Their latency figures are not directly comparable.

## Scope

This is AI-assisted research software. Open questions include performance under memory pressure, measured GPU service curves and longer held-out trace windows. For reproducibility reports, include your Python version, policy name and a small synthetic example. Keep raw prompts and trace files out of issues.

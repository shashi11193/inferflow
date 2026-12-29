"""Trace-driven serving simulator. Simulated clock in integer microseconds."""
from collections import OrderedDict, deque
from dataclasses import dataclass, field
import heapq
from math import ceil

# Four paired prompt/decode pipelines. Each prompt stage owns a prefix cache.
POLICIES = {
    "load": ("load", 1),
    "load_batch": ("load", 8),
    "predict_batch": ("predict", 8),
    "kv_batch": ("locality", 8),
    "predict_kv": ("kv", 1),
    "full": ("kv", 8),
}


class PrefixCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.data = OrderedDict()

    def match(self, blocks, touch=False):
        count = 0
        for key in blocks:
            if key not in self.data:
                break
            if touch:
                self.data.move_to_end(key)
            count += 1
        return count * 512

    def commit(self, blocks):
        for key in blocks:
            self.data[key] = None
            self.data.move_to_end(key)
            if len(self.data) > self.capacity:
                self.data.popitem(last=False)


@dataclass
class Lane:
    cache: PrefixCache
    prompt: deque = field(default_factory=deque)
    decode: deque = field(default_factory=deque)
    active: list = field(default_factory=list)
    current: int = -1
    busy: bool = False
    backlog: int = 0
    ready: int = 0
    outstanding: int = 0


def route(lanes, now, length, blocks, estimate, mode, width):
    # No target output lengths or future arrivals enter routing.
    def score(lane):
        if mode == "load":
            return lane.outstanding
        if mode == "locality":
            return lane.outstanding*512 - lane.cache.match(blocks)
        hit = lane.cache.match(blocks) if mode == "kv" else 0
        prefill = max(0, lane.ready-now) + lane.backlog + (length-hit)*50
        batch = min(width, lane.outstanding+1)
        service = estimate*(1800+200*batch)
        return max(prefill, lane.outstanding*service/batch) + service
    return min(range(len(lanes)), key=lambda i: score(lanes[i]))


def simulate(rows, policy, capacity=512):
    mode, width = POLICIES[policy]
    lanes = [Lane(PrefixCache(capacity)) for _ in range(4)]
    n = len(rows)
    if not n:
        raise ValueError("empty trace")
    start = [r["timestamp"]*1000 for r in rows]
    lengths = [r["input_length"] for r in rows]
    outputs = [r["output_length"] for r in rows]
    assert min(lengths+outputs) > 0 and start == sorted(start)
    # Intern complete prefix paths, avoiding reuse across divergent contexts.
    paths, blocks = {}, []
    for r in rows:
        path, parent = [], 0
        for block in r["hash_ids"][:r["input_length"]//512]:
            parent = paths.setdefault((parent, block), len(paths)+1)
            path.append(parent)
        blocks.append(path)
    events = [(t, 3, i) for i, t in enumerate(start)]
    heapq.heapify(events)
    left = outputs.copy()
    first, end = [None]*n, [None]*n
    estimate = 256.0
    reuse = executed = steps = generated = peak = 0

    def begin(lane, k):
        nonlocal reuse, executed
        i = lane.prompt.popleft()
        lane.current = i
        hit = lane.cache.match(blocks[i], touch=True)
        reuse += hit
        executed += lengths[i]-hit
        lane.backlog -= lengths[i]*50
        lane.ready = now + 100 + (lengths[i]-hit)*50
        lane.busy = True
        heapq.heappush(events, (lane.ready, 0, k))

    def step(lane, k):
        while lane.decode and len(lane.active) < width:
            lane.active.append(lane.decode.popleft())
        if lane.active:
            heapq.heappush(events, (now+1800+200*len(lane.active), 2, k))

    while events:
        now, kind, key = heapq.heappop(events)
        if kind == 3:
            i = key
            k = route(lanes, now, lengths[i], blocks[i], estimate, mode, width)
            lane = lanes[k]
            lane.outstanding += 1
            lane.prompt.append(i)
            lane.backlog += lengths[i]*50
            if not lane.busy:
                begin(lane, k)
        elif kind == 0:
            k = key
            lane = lanes[k]
            lane.busy = False
            # Only a finished prefill can populate the cache.
            lane.cache.commit(blocks[lane.current])
            heapq.heappush(events, (now+500, 1, (k, lane.current)))
            if lane.prompt:
                begin(lane, k)
        elif kind == 1:
            k, i = key
            lane = lanes[k]
            lane.decode.append(i)
            if not lane.active:
                step(lane, k)
        else:
            k = key
            lane = lanes[k]
            steps += 1
            peak = max(peak, len(lane.active))
            survivors = []
            for i in lane.active:
                assert end[i] is None
                if first[i] is None:
                    first[i] = now-start[i]
                left[i] -= 1
                generated += 1
                if left[i]:
                    survivors.append(i)
                else:
                    end[i] = now-start[i]
                    lane.outstanding -= 1
                    estimate = .9*estimate+.1*outputs[i]
            lane.active = survivors
            step(lane, k)

    assert generated == sum(outputs) and reuse+executed == sum(lengths)
    assert not any(left) and all(x is not None for x in end)
    assert all(not l.outstanding and not l.backlog and not l.busy for l in lanes)
    def pct(values, p):
        return sorted(values)[ceil(p*n/100)-1]/1000
    return dict(requests=n, p50_ms=pct(end,50), p99_ms=pct(end,99),
                ttft99_ms=pct(first,99), reuse_pct=round(100*reuse/sum(lengths),3),
                peak_batch=peak, mean_batch=round(generated/steps,3),
                output_tokens=generated, prefill_tokens=executed,
                requests_s=round(n*1000000/(now-start[0]),3))

"""InferFlow: deterministic staged inference queues with failure and retry events."""
from collections import defaultdict, deque
from math import ceil
from random import Random

SEEDS = (17, 43, 101)
POLICIES = ("rr", "load", "aware")


def trace(seed):
    rng = Random(seed)
    jobs = []
    t = 0
    for i in range(900):
        t += rng.randint(1, 5) if i % 90 >= 12 else 0
        jobs.append((t, rng.randint(2, 10), rng.randint(4, 20), rng.randint(1, 6)))
    faults = []
    for start in range(80, 2400, 150):
        faults.append((start, rng.randrange(8), rng.randint(25, 65)))
    faults.extend((1060, worker, 55) for worker in (0, 3, 4))
    return jobs, faults


def percentile(values, p):
    return sorted(values)[ceil(len(values)*p/100)-1]


def simulate(jobs, faults, policy):
    assert policy in POLICIES
    delay = 2 if policy == "aware" else 12
    pools = (range(3), range(3, 8))
    ready, transitions = defaultdict(list), defaultdict(list)
    for i, (arrival, prompt, output, transfer) in enumerate(jobs):
        assert min(prompt, output, transfer) > 0
        ready[arrival].append((i, 0))
    for start, worker, duration in faults:
        assert duration > delay
        for offset, kind in ((0, "crash"), (delay, "notice"), (duration, "up")):
            transitions[start+offset].append((worker, kind))

    queues = [deque() for _ in range(8)]
    backlog, cursor = [0]*8, [0, 0]
    down, known, owners, done, first = set(), set(), {}, {}, {}
    work = waste = retries = probes = 0
    for tick in range(50000):
        for w, kind in transitions.pop(tick, ()):
            if kind == "crash":
                assert w not in down
                down.add(w)
            elif kind == "up":
                known.remove(w)
                down.remove(w)
            else:
                known.add(w)
                while queues[w]:
                    i, phase, remaining = queues[w].popleft()
                    assert owners.pop(i) == w
                    waste += (jobs[i][phase+1]-remaining)*(8 if phase == 0 else 1)
                    backlog[w] -= remaining
                    retries += 1
                    ready[tick].append((i, phase))
                assert backlog[w] == 0

        for i, phase in ready.pop(tick, ()):
            assert i not in owners and i not in done
            pool = pools[phase]
            w = None
            if policy == "rr":
                for _ in pool:
                    probes += 1
                    candidate = pool[cursor[phase] % len(pool)]
                    cursor[phase] += 1
                    if candidate not in known:
                        w = candidate
                        break
            else:
                probes += len(pool)
                w = min((j for j in pool if j not in known),
                        key=backlog.__getitem__, default=None)
            if w is None:
                ready[tick+1].append((i, phase))
                continue
            duration = jobs[i][phase+1]
            queues[w].append([i, phase, duration])
            owners[i] = w
            backlog[w] += duration

        for w, q in enumerate(queues):
            if not q or w in down:
                continue
            i, phase, _ = q[0]
            assert owners[i] == w
            if phase:
                first.setdefault(i, tick+1-jobs[i][0])
            work += 1 if phase else 8
            q[0][2] -= 1
            backlog[w] -= 1
            if not q[0][2]:
                q.popleft()
                del owners[i]
                if phase:
                    assert i not in done
                    done[i] = tick+1-jobs[i][0]
                else:
                    ready[tick+1+jobs[i][3]].append((i, 1))
        if len(done) == len(jobs):
            break
    assert len(done) == len(first) == len(jobs) and not owners and not ready
    assert not any(queues) and not any(backlog)
    assert work == waste + sum(8*p+d for _, p, d, _ in jobs)
    return dict(lat=[done[i] for i in range(len(jobs))], first=list(first.values()),
                work=work, waste=waste, retries=retries, probes=probes,
                elapsed=tick+1, delay=delay)


def misses(run):
    return sum(x > 100 for x in run["lat"])


def compare(candidate, base):
    tail = 1-percentile(candidate["lat"],99)/percentile(base["lat"],99)
    miss = 1-misses(candidate)/misses(base) if misses(base) else 0
    extra = candidate["work"]/base["work"]-1
    return tail, miss, extra


def passes(values):
    tail, miss, extra = values
    return int(tail >= .15-1e-12 and miss >= .20-1e-12 and extra <= .05+1e-12)


def benchmark():
    runs = {p: [] for p in POLICIES}
    for seed in SEEDS:
        jobs, faults = trace(seed)
        for p in POLICIES:
            runs[p].append(simulate(jobs, faults, p))
    metrics = {}
    for p, group in runs.items():
        lat = sum((r["lat"] for r in group), [])
        first = sum((r["first"] for r in group), [])
        row = dict(p50=percentile(lat,50), p95=percentile(lat,95), p99=percentile(lat,99),
                   misses=sum(map(misses,group)), tokens=sum(r["work"] for r in group),
                   ttft99=percentile(first,99), probes=sum(r["probes"] for r in group),
                   rps=1000*len(lat)/sum(r["elapsed"] for r in group),
                   tenant_max=max(sum(x>100 for x in lat[i::3])/len(lat[i::3]) for i in range(3)))
        metrics.update({p+"_"+k:v for k,v in row.items()})
    for p, key in (("rr","passes"),("load","load_passes")):
        metrics[key] = min(passes(compare(a,b)) for a,b in zip(runs["aware"],runs[p]))
    metrics.update(completions_per_policy=len(lat), dropped=0, invariant_errors=0)
    return metrics


if __name__ == "__main__":
    import json
    print(json.dumps(benchmark(), sort_keys=True))

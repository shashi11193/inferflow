import json
from pathlib import Path
from inferflow import POLICIES, simulate

def benchmark():
    report = {}
    for trace in ("conversation", "toolagent"):
        rows = list(map(json.loads, Path(trace+".jsonl").read_text().splitlines()))
        report[trace] = {name: simulate(rows, name) for name in POLICIES}
    return report

if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2, sort_keys=True))

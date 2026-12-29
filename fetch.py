"""Download two bounded trace prefixes and verify normalized content."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

REV = "60202e4c1fa26d75df25dc3536749461e2f1612c"
BASE = f"https://raw.githubusercontent.com/kvcache-ai/Mooncake/{REV}/FAST25-release/traces/"
EXPECTED = {
    "conversation": "ff4423c7202c0876fcc202c632b47aad0002db4769a5c70f7a54595a0ef6b387",
    "toolagent": "16685bbc3c6ddb806c9d31be26d431b48e5170b3505f9fed42ac697286ff4078",
}


def fetch(name):
    lines = []
    with urlopen(BASE+name+"_trace.jsonl", timeout=25) as stream:
        for _ in range(1000):
            row = json.loads(stream.readline(65536))
            lines.append(json.dumps(row, separators=(",", ":"))+"\n")
    data = "".join(lines).encode()
    if hashlib.sha256(data).hexdigest() != EXPECTED[name]:
        raise ValueError("Unexpected trace prefix: "+name)
    Path(name+".jsonl").write_bytes(data)


if __name__ == "__main__":
    for trace in EXPECTED:
        fetch(trace)

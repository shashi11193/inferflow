"""Offline example with four simultaneous prompts and a later shared prefix."""
from inferflow import POLICIES, simulate


def main():
    rows = [dict(timestamp=t, input_length=1024, output_length=32,
                 hash_ids=[10, i+20])
            for i, t in enumerate([0, 0, 0, 0, 15, 20, 125, 130])]
    print("policy           p99_ms   reuse_pct   peak_batch")
    for name in POLICIES:
        result = simulate(rows, name)
        print(f"{name:16} {result['p99_ms']:7.2f} {result['reuse_pct']:11.2f}"
              f" {result['peak_batch']:12d}")


if __name__ == "__main__":
    main()

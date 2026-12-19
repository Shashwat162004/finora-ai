"""Compare warm and uncached analytics reads. No network, app server or login required."""
import json
from statistics import median
from time import perf_counter
from finora_api import REPORTS, report

name = "analytics/dashboard.json"


def uncached():
    with (REPORTS/name).open(encoding="utf-8-sig") as f:
        return json.load(f)


def cached():
    return report(name)


def measure(fn):
    samples = []
    for _ in range(20):
        start = perf_counter()
        fn()["tables"]["monthly"][:12]
        samples.append((perf_counter()-start)*1000)
    return median(samples)


if __name__ == "__main__":
    if uncached() != cached():
        raise SystemExit("Snapshot changed. Retry when report generation finishes.")
    print("Median of 20 local snapshot reads, excluding API and database time")
    print(f"Uncached: {measure(uncached):.4f} ms")
    print(f"Warm cache: {measure(cached):.4f} ms")

"""CLI entry for input-volume comparisons. Prefer: python -m bench.bench"""
from .harness import benchmark
import argparse
from pathlib import Path

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--film", type=Path)
    a = p.parse_args()
    benchmark(a.out, a.film)

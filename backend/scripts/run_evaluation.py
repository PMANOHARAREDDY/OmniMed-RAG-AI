"""CLI wrapper to run the OmniMed-RAG live prototype evaluation over held-out benchmarks."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.evaluation.runner import run_live_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run OmniMed-RAG live prototype evaluation")
    parser.add_argument("--mode", choices=["quick", "full"], default="quick")
    parser.add_argument("--configs", nargs="+", default=["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7"])
    args = parser.parse_args()

    report = run_live_evaluation(mode=args.mode, configs=args.configs, save_outputs=True)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

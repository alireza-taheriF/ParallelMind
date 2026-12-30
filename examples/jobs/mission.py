"""Run the explicitly authorized public-board example."""

import argparse
import asyncio
import json
from pathlib import Path

from parallelmind.boards import discover
from parallelmind.profile import atomic

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", type=Path, default=Path(__file__).with_name("candidate.json")
    )
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--trust-env", action="store_true")
    parser.add_argument("--metrics", type=Path)
    parser.add_argument("--trace")
    args = parser.parse_args()
    result = asyncio.run(
        discover(
            json.loads(args.profile.read_text()),
            args.verify,
            args.trust_env,
            args.trace,
        )
    )
    if args.metrics:
        atomic(
            args.metrics,
            json.dumps(
                {k: v for k, v in result.items() if k != "results"}, indent=2
            ).encode(),
        )
    print(json.dumps(result))

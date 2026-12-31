"""Explicit one-pass sample. Keep returned links private."""

import argparse
import asyncio
import json
from pathlib import Path

from parallelmind.network import Network
from parallelmind.opportunities import search

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--allow-public", required=True, action="store_true")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--trust-env", action="store_true")
    p.add_argument("--summary", action="store_true")
    args = p.parse_args()
    task = json.loads(Path("examples/opportunities.json").read_text())
    out = asyncio.run(
        search(
            **task,
            net=Network(slots=4, per_domain=1, interval=1, trust_env=args.trust_env),
            check=args.verify,
        )
    )
    print(json.dumps(out["summary"] if args.summary else out))

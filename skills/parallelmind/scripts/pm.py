"""Use only local runtime files. Never install packages or fetch code."""

import sys, json
from pathlib import Path

root = Path(__file__).resolve().parent
bundled = (root / "parallelmind/__init__.py").is_file()
if bundled:
    sys.path.insert(0, str(root))
try:
    import parallelmind
    from parallelmind.cli import main
except ImportError as exc:
    print(
        json.dumps(
            dict(
                mode=None,
                missing=exc.name,
                bundled=bundled,
                next="Run minimal.py doctor or probe authorized MCP",
            )
        )
    )
    sys.exit(2)
if __name__ == "__main__":
    main()

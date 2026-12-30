"""Build distributions from a clean checkout with uv installed."""

import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

dist = Path("dist")
dist.mkdir(exist_ok=True)
subprocess.run(["uv", "build", "--wheel"], check=True)


def files(p):
    return sorted(
        f for f in Path(p).rglob("*") if f.is_file() and "__pycache__" not in f.parts
    )


for name in ["parallelmind", "parallelmind-lite"]:
    with ZipFile(dist / (name + ".zip"), "w", ZIP_DEFLATED) as z:
        for f in files("skills/" + name):
            z.write(f, f.relative_to("skills"))
        if name == "parallelmind":
            for f in files("src/parallelmind"):
                z.write(f, "parallelmind/scripts/" + str(f.relative_to("src")))
            z.write("LICENSE", "parallelmind/LICENSE")
with ZipFile(dist / "ParallelMind-source.zip", "w", ZIP_DEFLATED) as z:
    for directory in (
        ".github/workflows",
        "src",
        "skills",
        "examples",
        "docs",
        "tests",
        "benchmarks",
        "reports",
    ):
        for f in files(directory):
            z.write(f, "parallelmind/" + str(f))
    for f in [
        "README.md",
        "LICENSE",
        "CHANGELOG.md",
        "pyproject.toml",
        "uv.lock",
        "package.py",
        ".gitignore",
        "mission.json",
    ]:
        z.write(f, "parallelmind/" + f)

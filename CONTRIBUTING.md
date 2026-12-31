# Contributing to ParallelMind

Start with [the developer guide](docs/development.md) or choose a [starter task](docs/first-issues.md). Fork the repository, branch from the development line you intend to change and keep each pull request focused on one behavior.

1. Reproduce the issue with a local fixture. Include the failing assertion first when practical.
2. Keep mission data separate from trusted configuration. Preserve existing JSON shapes, deny access by default and cover cancellation and failure.
3. Run uv sync --locked, uv run pytest -q and uv run ruff check src tests cloud. For gateway work run bash benchmarks/cloud-test.sh in a disposable environment with the gateway dependencies installed.
4. For a speed claim include raw samples, runtime versions, workload, baseline, equality check, first-useful-result time and any excluded costs. Never benchmark by flooding a public site.
5. Update the affected guides. Include translations for changed installation or safety instructions. Link the relevant test output in your pull request.

Do not submit live application records, browser state, secrets, private prompts, datasets of uncertain provenance or cloud logs. Contributions are under the [MIT license](LICENSE). Follow the [code of conduct](CODE_OF_CONDUCT.md).

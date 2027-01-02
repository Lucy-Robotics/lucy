from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / "workflows"


def pixi_steps():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values():
            for step in job.get("steps", []):
                if "setup-pixi@" in step.get("uses", ""):
                    yield path.name, step["with"]


def test_only_dev_writes_the_pixi_caches():
    steps = list(pixi_steps())
    assert steps
    for workflow, options in steps:
        if options.get("cache") is False:
            continue
        assert options.get("cache-write") == "${{ github.ref == 'refs/heads/dev' }}", workflow


def test_dev_writes_the_cache_the_minimal_e2e_reads():
    keys = {(name, options.get("environments"), options.get("pixi-version")) for name, options in pixi_steps()}
    assert ("ci.yml", "minimal-e2e", "v0.86.0") in keys

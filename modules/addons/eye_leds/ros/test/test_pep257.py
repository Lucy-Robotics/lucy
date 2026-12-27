from pathlib import Path

from ament_pep257.main import main
import pytest


@pytest.mark.linter
@pytest.mark.pep257
def test_pep257():
    # "." would be the caller's cwd, the repo root under the coverage step.
    pkg_root = Path(__file__).resolve().parents[1]
    rc = main(argv=[str(pkg_root)])
    assert rc == 0, "Found code style errors / warnings"

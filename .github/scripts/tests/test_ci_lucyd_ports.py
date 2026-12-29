import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ci_lucyd


def test_the_api_port_is_the_one_lucyd_gave_to_the_robot(tmp_path, monkeypatch):
    monkeypatch.setattr(ci_lucyd, "RUN", tmp_path)
    (tmp_path / "instances.json").write_text(json.dumps([
        {"instance": "arm", "port_of": {"core.zenohd@arm": 7500, "core.api@arm": 9181}},
        {"instance": "car", "port_of": {"core.api@car": 9182}},
    ]))
    assert ci_lucyd.api_port("arm") == 9181

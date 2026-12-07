import json
import sys
from functools import partial
from urllib.request import ProxyHandler, build_opener

from scripts import demo


def test_local_demo_releases_temporary_database(monkeypatch, tmp_path):
    def read_seeded_venues(base_url, _step):
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"{base_url}/venues", timeout=5) as response:
            assert json.load(response)["total"] > 0

    temporary_directory = partial(demo.tempfile.TemporaryDirectory, dir=tmp_path)
    monkeypatch.setattr(demo.tempfile, "TemporaryDirectory", temporary_directory)
    monkeypatch.setattr(demo, "run_demo", read_seeded_venues)
    monkeypatch.setattr(sys, "argv", ["demo"])

    assert demo.main() == 0
    assert list(tmp_path.iterdir()) == []

from pathlib import Path

import pytest

from scripts.check_architecture import violations


def test_application_respects_architecture():
    assert violations(Path.cwd()) == []


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"src/modules/a/services/read.py": "from sqlalchemy import select"}, "business layer"),
        (
            {"src/modules/a/services/read.py": "from src.common.schemas import Reply"},
            "business layer",
        ),
        ({"src/modules/a/rules.py": "from fastapi import Request"}, "business layer"),
        (
            {"src/modules/a/routers/items.py": "from ..repositories.items import Repository"},
            "router imports data layer",
        ),
        ({"src/modules/a/routers/items.py": "from sqlalchemy import select"}, "router imports"),
        ({"src/modules/a/routers/items.py": "from ..models import Item"}, "imports ORM model"),
        (
            {"src/modules/a/repositories/items.py": "from ..services.items import Service"},
            "repository imports upper layer",
        ),
        (
            {"src/modules/a/services/read.py": "from ..routers.items import router"},
            "business layer imports upper layer",
        ),
        (
            {
                "src/modules/a/repositories/read.py": (
                    "from ...b.repositories.items import Repository"
                )
            },
            "private module",
        ),
        (
            {
                "src/modules/a/records.py": "from ..b.records import Item",
                "src/modules/b/records.py": "from ..a.records import Item",
            },
            "dependency cycle",
        ),
    ],
)
def test_checker_detects_forbidden_imports_and_cycles(tmp_path, files, expected):
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    assert any(expected in finding for finding in violations(tmp_path))


def test_checker_accepts_repositories_and_public_records(tmp_path):
    files = {
        "src/modules/a/services/items.py": "from ..repositories.items import Repository",
        "src/modules/a/repositories/items.py": "from src.modules.b.models import Item",
        "src/modules/a/dependencies.py": "from src.modules.b.repositories.items import Reader",
        "src/modules/a/records.py": "from src.modules.b.records import Item",
    }
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    assert violations(tmp_path) == []

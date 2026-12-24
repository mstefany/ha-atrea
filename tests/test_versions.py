"""The tests run against the library version that users get."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
MANIFEST = ROOT / "custom_components" / "atrea_modbus" / "manifest.json"


def test_library_version_is_the_same_in_both_files() -> None:
    required = [
        requirement
        for requirement in json.loads(MANIFEST.read_text())["requirements"]
        if requirement.startswith("atrea-modbus==")
    ]
    tested = [
        line.strip()
        for line in (ROOT / "requirements_test.txt").read_text().splitlines()
        if line.startswith("atrea-modbus")
    ]
    assert len(required) == 1
    assert tested == required

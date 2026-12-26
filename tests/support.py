"""Shared bits of the host tests (python3 -m unittest discover -s tests).

SparkCore carries no board ports: the boards keep theirs (H7-Prototype/HwTest,
Thermocouple-prototype/HwTest). The host tests use two small fixture ports
(tests/fixtures/ports: a Cortex-M7 and a Cortex-M33 board) and, when given,
real board repositories: SPARKCORE_BOARDS=../H7-Prototype:../Thermocouple-prototype
(a repository root with HwTest/board.json, or the folder with board.json)."""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))
FIXTURES = ROOT / "tests" / "fixtures" / "ports"
M7_BOARD = FIXTURES / "m7-fixture"
M33_BOARD = FIXTURES / "m33-fixture"
BOARDS = (M7_BOARD, M33_BOARD)
CC = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")


def real_boards():
    """Board folders (with board.json) named in SPARKCORE_BOARDS."""
    found = []
    for item in filter(None, os.environ.get("SPARKCORE_BOARDS", "").split(os.pathsep)):
        path = Path(item).expanduser().resolve()
        if (path / "HwTest" / "board.json").is_file():
            path = path / "HwTest"
        if not (path / "board.json").is_file():
            raise FileNotFoundError(f"SPARKCORE_BOARDS: no board.json in {item} or {item}/HwTest")
        found.append(path)
    return found

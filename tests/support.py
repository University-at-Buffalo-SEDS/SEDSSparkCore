"""Shared bits of the host tests (python3 -m unittest discover -s tests)."""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))
H7_BOARD = ROOT / "boards" / "h7-prototype"
TC_BOARD = ROOT / "boards" / "thermocouple-u535"
CC = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")

"""SparkCore's hard rules as a check (docs/safety.md), for SparkCore's own tests
and for a board repository's tests over its hardware test sources:

- Nothing writes option bytes (e.g. CPUFREQ_BOOST): no option-byte keys,
  registers or HAL calls, on any board. Reading the current option bytes
  (OPTSR*_CUR) is allowed.

A built image can be checked too (image_problems). Rules that belong to one
board's circuit live in that board's own repository."""

from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Iterable

SOURCE_SUFFIXES = {".c", ".h", ".s", ".S", ".ld", ".cmake", ".txt", ".py", ".json"}
SKIP_DIRS = {".git", "build", "__pycache__", "runs", ".deps", "target"}

OPTION_BYTES = re.compile(r"OPTKEYR|OPTSR_PRG|OPTSR2_PRG|OPTCCR|OPTSTRT|OPTSTART|OPTLOCK|FLASH_OPT_?KEY|"
                          r"OB_Unlock|OBProgram|OB_Launch|OBGetConfig|FLASH_OBProgramInitTypeDef|"
                          r"0x08192A3B|0x4C5D6E7F|\s-ob\b", re.IGNORECASE)
OPTION_READ = re.compile(r"OPTSR2?_CUR")
OPTION_WRITE = re.compile(r"OPTSR2?_CUR\s*(?:[|&^+-]?=)(?!=)")
# The option-byte keys: never in an image.
IMAGE_WORDS = (0x08192A3B, 0x4C5D6E7F)


def files(root: Path, explains: Iterable[Path] = ()) -> Iterable[tuple[Path, str]]:
    """(path relative to root, text) of every source under root; root may be a file."""
    root = Path(root)
    skip = {Path(p) for p in explains}
    paths = [root] if root.is_file() else sorted(root.rglob("*"))
    for path in paths:
        rel = path.relative_to(root.parent if root.is_file() else root)
        if path.is_file() and path.suffix in SOURCE_SUFFIXES and not SKIP_DIRS & set(rel.parts) and rel not in skip:
            yield rel, path.read_text(errors="replace")


def problems(sources: Iterable[tuple[Path, str]]) -> list[str]:
    """Every line that writes option bytes or touches an option byte register
    other than by reading OPTSR*_CUR."""
    found = []
    for rel, text in sources:
        for n, line in enumerate(text.splitlines(), 1):
            if OPTION_BYTES.search(line) and "FORBIDDEN_PROGRAMMER_ARGS" not in line:
                found.append(f"{rel}:{n}: nothing may write option bytes: {line.strip()}")
            if rel.suffix in (".c", ".h") and "OPTSR" in line and (not OPTION_READ.search(line) or OPTION_WRITE.search(line)):
                found.append(f"{rel}:{n}: option bytes may only be read (OPTSR*_CUR): {line.strip()}")
    return found


def scan(*roots, explains: Iterable[Path] = ()) -> list[str]:
    """problems() over every source under the given folders or files."""
    found = []
    for root in roots:
        found += problems(files(Path(root), explains))
    return found


def image_problems(image: Path) -> list[str]:
    data = Path(image).read_bytes()
    return [f"{image}: holds 0x{value:08X}" for value in IMAGE_WORDS if struct.pack("<I", value) in data]

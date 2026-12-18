"""Hard rules (docs/safety.md), checked over every source in the repository:

- VREFBUF is never used or enabled for the ADC (it damages the chip): no source
  may name or write it.
- Nothing writes option bytes (e.g. CPUFREQ_BOOST): no option-byte keys,
  registers or HAL calls. Reading the current option bytes is allowed.

Built images can be checked too: SPARKCORE_IMAGES=a.bin:b.bin (or .elf)."""
import os
import re
import struct
import unittest
from pathlib import Path

from support import ROOT

SOURCE_SUFFIXES = {".c", ".h", ".s", ".S", ".ld", ".cmake", ".txt", ".py", ".json"}
SKIP_DIRS = {".git", "build", "__pycache__", "runs"}
# The two docs and this file explain the rules, so they name what they forbid.
EXPLAINS = {Path("tests/test_safety.py"), Path("tests/test_runs.py")}  # the latter: refused arguments

VREFBUF = re.compile(r"VREFBUF|RCC_VREF_CLK|RCC_APB4(?:LP)?ENR_VREF|APB4_GRP1_PERIPH_VREF|0x58003C0|"
                     r"RCC_APB3ENR_VREFEN|0x4600740|0x5600740", re.IGNORECASE)
OPTION_BYTES = re.compile(r"OPTKEYR|OPTSR_PRG|OPTSR2_PRG|OPTCCR|OPTSTRT|OPTSTART|OPTLOCK|FLASH_OPT_?KEY|"
                          r"OB_Unlock|OBProgram|OB_Launch|OBGetConfig|FLASH_OBProgramInitTypeDef|"
                          r"0x08192A3B|0x4C5D6E7F|\s-ob\b", re.IGNORECASE)
# The one allowed mention: reading the current option bytes (OPTSR*_CUR).
OPTION_READ = re.compile(r"OPTSR2?_CUR")


def sources():
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT)
        if path.is_file() and path.suffix in SOURCE_SUFFIXES and not SKIP_DIRS & set(rel.parts) \
                and rel not in EXPLAINS:
            yield rel, path.read_text(errors="replace")


class Sources(unittest.TestCase):
    def test_nothing_uses_vrefbuf(self):
        found = [f"{rel}:{n}: {line.strip()}" for rel, text in sources()
                 for n, line in enumerate(text.splitlines(), 1) if VREFBUF.search(line)]
        self.assertEqual(found, [], "VREFBUF must never be used or enabled (it damages the ADC)")

    def test_nothing_writes_option_bytes(self):
        found = [f"{rel}:{n}: {line.strip()}" for rel, text in sources()
                 for n, line in enumerate(text.splitlines(), 1)
                 if OPTION_BYTES.search(line) and "FORBIDDEN_PROGRAMMER_ARGS" not in line]
        self.assertEqual(found, [], "nothing may write option bytes")

    def test_option_bytes_only_read(self):
        for rel, text in sources():
            if rel.suffix not in (".c", ".h"):
                continue
            for n, line in enumerate(text.splitlines(), 1):
                if "OPTSR" in line:
                    self.assertRegex(line, OPTION_READ, f"{rel}:{n}")
                    self.assertNotRegex(line, r"OPTSR2?_CUR\s*(?:[|&^+-]?=)(?!=)", f"{rel}:{n}: written")

    def test_the_rules_are_documented(self):
        safety = (ROOT / "docs" / "safety.md").read_text()
        self.assertIn("VREFBUF", safety)
        self.assertIn("option bytes", safety)
        h7 = (ROOT / "boards" / "h7-prototype" / "README.md").read_text()
        self.assertIn("6 to 8.4 V, never above 10 V", h7)


class Images(unittest.TestCase):
    """Built images hold no VREFBUF address and no option-byte key."""

    def test_images(self):
        images = [Path(p) for p in os.environ.get("SPARKCORE_IMAGES", "").split(":") if p]
        if not images:
            self.skipTest("set SPARKCORE_IMAGES to check built images")
        for image in images:
            data = image.read_bytes()
            for value in (0x58003C00, 0x46007400, 0x56007400, 0x08192A3B, 0x4C5D6E7F):
                self.assertNotIn(struct.pack("<I", value), data, f"{image}: 0x{value:08X}")


if __name__ == "__main__":
    unittest.main()

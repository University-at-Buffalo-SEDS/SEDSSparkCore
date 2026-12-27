"""Hard rules (docs/safety.md, host/sparkcore/safety.py), checked over every
source in the repository and over the board repositories given in
SPARKCORE_BOARDS (see support.py):

- Nothing writes option bytes (e.g. CPUFREQ_BOOST): no option-byte keys,
  registers or HAL calls, on any board. Reading the current option bytes is
  allowed.

Board-specific rules (such as the H7 Prototype's) live in that board's own
repository. Built images can be checked too: SPARKCORE_IMAGES=a.bin:b.bin (or .elf)."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from support import BOARDS, ROOT, real_boards

from sparkcore import safety

# These explain the rules, so they name what they forbid.
EXPLAINS = {Path("tests/test_safety.py"), Path("tests/test_runs.py"),  # the latter: refused arguments
            Path("host/sparkcore/safety.py")}


class Sources(unittest.TestCase):
    def test_repository(self):
        self.assertEqual(safety.scan(ROOT, explains=EXPLAINS), [])

    def test_the_check_finds_what_it_must(self):
        bad = [(Path("a.c"), "FLASH->OPTKEYR = 0x4C5D6E7F;"), (Path("b.c"), "FLASH->OPTKEYR = 0x08192A3B;"),
               (Path("c.c"), "FLASH->OPTSR2_PRG |= FLASH_OPTSR2_CPUFREQ_BOOST;"), (Path("d.c"), "FLASH->OPTSR2_CUR = 1;"),
               (Path("e.sh"), "STM32_Programmer_CLI -c port=SWD -ob nSWBOOT0=0")]
        self.assertEqual(len({line.split(":")[0] for line in safety.problems(bad)}), 5)
        self.assertEqual(safety.problems([(Path("f.c"), "if (FLASH->OPTSR2_CUR & FLASH_OPTSR2_CPUFREQ_BOOST)")]), [])

    def test_board_specific_registers_are_not_sparkcore_rules(self):
        """SparkCore is generic: naming a peripheral one board forbids (VREFBUF on the H7
        Prototype) is that board's own test's business."""
        lines = [(Path("a.c"), "RCC->APB4ENR |= RCC_APB4ENR_VREFEN;"), (Path("b.c"), "VREFBUF->CSR |= VREFBUF_CSR_ENVR;"),
                 (Path("c.c"), "#define VREFBUF_NS 0x46007400UL"), (Path("d.c"), "#define VREFBUF_BASE 0x58003C00UL")]
        self.assertEqual(safety.problems(lines), [])

    def test_ports_with_a_stray_line(self):
        """A port naming VREFBUF passes; an option-byte write is caught on every port."""
        with tempfile.TemporaryDirectory() as tmp:
            for board in BOARDS:
                copy = Path(tmp) / board.name
                shutil.copytree(board, copy)
                stray = copy / "src" / "stray.c"
                stray.write_text("VREFBUF->CSR |= VREFBUF_CSR_ENVR;\n")
                self.assertEqual(safety.scan(copy), [], board.name)
                stray.write_text("FLASH->OPTKEYR = 0x08192A3B;\n")
                self.assertEqual(len(safety.scan(copy)), 1, board.name)

    def test_fixture_ports(self):
        for board in BOARDS:
            self.assertEqual(safety.scan(board), [], board.name)

    def test_board_repositories(self):
        """The hardware test sources of the boards in SPARKCORE_BOARDS."""
        boards = real_boards()
        if not boards:
            self.skipTest("set SPARKCORE_BOARDS to check board repositories")
        for board in boards:
            self.assertEqual(safety.scan(board), [], board)

    def test_the_rules_are_documented(self):
        doc = (ROOT / "docs" / "safety.md").read_text()
        self.assertNotIn("VREFBUF", doc)  # board-specific: in the board's repository
        self.assertIn("option bytes", doc)


class Images(unittest.TestCase):
    """Built images hold no option-byte key."""

    def test_the_check_finds_what_it_must(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "a.bin"
            image.write_bytes(bytes.fromhex("003C0058") + bytes.fromhex("00744600") + bytes.fromhex("00745600"))
            self.assertEqual(safety.image_problems(image), [])  # VREFBUF addresses: board business
            image.write_bytes(bytes.fromhex("3B2A1908") + bytes.fromhex("7F6E5D4C"))
            self.assertEqual(len(safety.image_problems(image)), 2)

    def test_images(self):
        images = [Path(p) for p in os.environ.get("SPARKCORE_IMAGES", "").split(":") if p]
        if not images:
            self.skipTest("set SPARKCORE_IMAGES to check built images")
        for image in images:
            self.assertEqual(safety.image_problems(image), [])


if __name__ == "__main__":
    unittest.main()

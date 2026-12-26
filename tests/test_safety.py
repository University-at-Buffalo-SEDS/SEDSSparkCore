"""Hard rules (docs/safety.md, host/sparkcore/safety.py), checked over every
source in the repository and over the board repositories given in
SPARKCORE_BOARDS (see support.py):

- VREFBUF is never used or enabled for the ADC (it damages the chip): no source
  may name or write it.
- Nothing writes option bytes (e.g. CPUFREQ_BOOST): no option-byte keys,
  registers or HAL calls. Reading the current option bytes is allowed.

Built images can be checked too: SPARKCORE_IMAGES=a.bin:b.bin (or .elf)."""
import os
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
        bad = [(Path("a.c"), "RCC->APB4ENR |= RCC_APB4ENR_VREFEN;"), (Path("b.c"), "FLASH->OPTKEYR = 0x08192A3B;"),
               (Path("c.c"), "FLASH->OPTSR2_PRG |= FLASH_OPTSR2_CPUFREQ_BOOST;"), (Path("d.c"), "FLASH->OPTSR2_CUR = 1;"),
               (Path("e.sh"), "STM32_Programmer_CLI -c port=SWD -ob nSWBOOT0=0")]
        self.assertEqual(len({line.split(":")[0] for line in safety.problems(bad)}), 5)
        self.assertEqual(safety.problems([(Path("f.c"), "if (FLASH->OPTSR2_CUR & FLASH_OPTSR2_CPUFREQ_BOOST)")]), [])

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
        self.assertIn("VREFBUF", doc)
        self.assertIn("option bytes", doc)


class Images(unittest.TestCase):
    """Built images hold no VREFBUF address and no option-byte key."""

    def test_images(self):
        images = [Path(p) for p in os.environ.get("SPARKCORE_IMAGES", "").split(":") if p]
        if not images:
            self.skipTest("set SPARKCORE_IMAGES to check built images")
        for image in images:
            self.assertEqual(safety.image_problems(image), [])


if __name__ == "__main__":
    unittest.main()

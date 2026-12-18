"""The board ports against their manifests: every test and benchmark in
board.json exists in the sources, every sweep rises from the slowest step to
exactly the maximum board.json gives for that bus, and (H7) the peripheral
clock matches the board's CubeMX code when an H7-Prototype checkout is there
(H7_ROOT, default ../H7-Prototype)."""
import os
import re
import unittest
from pathlib import Path

from support import H7_BOARD, ROOT, TC_BOARD

from sparkcore.manifest import load

KNOWN_BENCHMARKS = {"cpu", "memory", "crypto", "math", "irq", "dma", "adc", "storage", "frame"}


def board_sources(board):
    return "\n".join(p.read_text() for p in sorted((board / "src").glob("*.c")))


def table(text, name):
    """Numbers of `static const uint32_t name[] = {...}`."""
    m = re.search(r"\b" + name + r"\[\]\s*=\s*\{([^}]*)\}", text)
    assert m, name
    return [int(v.strip().rstrip("u"), 0) for v in m.group(1).split(",") if v.strip()]


def define(text, name):
    m = re.search(r"#define " + name + r" (\d+)u", text)
    assert m, name
    return int(m.group(1))


def rising_to(values, top):
    return all(a < b for a, b in zip(values, values[1:])) and values[-1] == top


class Manifests(unittest.TestCase):
    def test_every_board(self):
        for board in (H7_BOARD, TC_BOARD):
            mf = load(board)
            src = board_sources(board)
            for test in mf.tests:
                cname = test.name.replace("-", "_")
                self.assertRegex(src, r"\bvoid test_" + cname + r"_run\(void\)\s*\{", f"{board.name}: {test.name}")
                if test.live:
                    self.assertRegex(src, r"\bvoid test_" + cname + r"_live\(void\)\s*\{", f"{board.name}: {test.name}")
            self.assertLessEqual(set(mf.bench_names), KNOWN_BENCHMARKS)
            cmake = (ROOT / "cmake" / "sparkcore.cmake").read_text()
            for name in mf.bench_names:
                self.assertIn(name, re.search(r"set\(SPARKCORE_KNOWN_BENCHMARKS ([^)]*)\)", cmake).group(1).split())


class H7Sweeps(unittest.TestCase):
    """Every bus is swept slowest to fastest, up to the most the hardware supports."""

    @classmethod
    def setUpClass(cls):
        cls.mf = load(H7_BOARD)
        cls.src = {p.name: p.read_text() for p in (H7_BOARD / "src").glob("*.c")}

    def bus_max(self, test):
        return self.mf.bus_for(test).max

    def test_every_bus_has_a_sweep(self):
        self.assertEqual({b.test for b in self.mf.buses}, {"h7", "ram", "flash", "adc", "dac", "sd", "can", "uart"})

    def test_rate_tables(self):
        for test, file, rates, top in (("adc", "test_analog.c", "s_adc_rates", "ADC_MAX_HZ"),
                                       ("dac", "test_analog.c", "s_dac_rates", "DAC_MAX_RATE"),
                                       ("sd", "test_io.c", "s_sd_khz", "SD_MAX_KHZ"),
                                       ("uart", "test_io.c", "s_bauds", "UART_MAX_BAUD")):
            text = self.src[file]
            self.assertEqual(define(text, top), self.bus_max(test), test)
            self.assertTrue(rising_to(table(text, rates), self.bus_max(test)), test)
            self.assertRegex(text, r"\.max_(?:rate|baud) = " + top, test)

    def test_can(self):
        text = self.src["test_io.c"]
        kbit = [int(m) for m in re.findall(r"\{(\d+)u, \d+u, \d+u, \d+u\}", text.split("s_can_steps[] =")[1].split(";")[0])]
        self.assertTrue(rising_to(kbit, self.bus_max("can")))
        self.assertEqual(define(text, "CAN_MAX_KBIT"), self.bus_max("can"))

    def test_memories(self):
        text = self.src["test_memory.c"]
        khz = [int(m) for m in re.findall(r"\{(\d+)u, RCC_OSPICLKSOURCE", text)]
        self.assertTrue(rising_to(khz, self.bus_max("ram")))
        self.assertEqual(self.bus_max("ram"), self.bus_max("flash"))
        self.assertEqual(define(text, "SWEEP_MAX_KHZ"), self.bus_max("ram"))
        self.assertEqual(text.count("if (!steps_ok()) return;"), 2, "both tests check the table first")

    def test_core_clock(self):
        text = self.src["test_h7.c"]
        steps = re.search(r"s_clock_steps\[\] = \{(.*?)\};", text, re.S).group(1)
        khz = [5000 * int(n) // int(p) for n, p in re.findall(r"\{(\d+), (\d+)\}", steps)]
        self.assertTrue(rising_to(khz, self.bus_max("h7")))
        self.assertIn(520000, khz, "the firmware's own clock is a step")
        # 550 MHz only when CPUFREQ_BOOST is already set: read, never written.
        self.assertIn("FLASH->OPTSR2_CUR", text)
        self.assertRegex(text, r"\.max_rate = boost \? khz\[CLOCK_STEPS - 1u\] : FIRMWARE_KHZ")


class H7FlashLayout(unittest.TestCase):
    """The test image is whole 128 KiB sectors of internal flash, and the
    sectors the tests write (HyperFlash test sector) are outside it, in the
    linker script and in the C sources alike."""

    SECTOR = 128 * 1024

    def setUp(self):
        self.ld = (H7_BOARD / "hwtest.ld").read_text()

    def ld_number(self, name):
        m = re.search(r"\b" + name + r" = (0x[0-9A-Fa-f]+)(?: \+ (0x[0-9A-Fa-f]+))?;", self.ld)
        self.assertTrue(m, name)
        return int(m.group(1), 16) + (int(m.group(2), 16) if m.group(2) else 0)

    def flash_region(self):
        m = re.search(r"FLASH \(rx\)\s*: ORIGIN = (0x[0-9A-Fa-f]+), LENGTH = (\d+)K", self.ld)
        return int(m.group(1), 16), int(m.group(2)) * 1024

    def test_whole_sectors_that_fit(self):
        origin, length = self.flash_region()
        self.assertEqual(origin, 0x08000000)
        self.assertEqual(length % self.SECTOR, 0)
        self.assertLessEqual(origin + length, 0x08100000, "STM32H735: 1 MiB of internal flash")
        self.assertGreaterEqual(length, 2 * self.SECTOR, "room for every test and benchmark (about 138 KiB)")

    def test_scratch_past_the_slots_and_inside_the_chip(self):
        start, end = self.ld_number("__spk_scratch_start"), self.ld_number("__spk_scratch_end")
        slot_b_end, chip_end = self.ld_number("__spk_hyperflash_slot_b_end"), self.ld_number("__spk_hyperflash_end")
        self.assertGreaterEqual(start, slot_b_end)
        self.assertLessEqual(end, chip_end)
        mem = (H7_BOARD / "src" / "test_memory.c").read_text()
        flash_map = int(re.search(r"#define FLASH_MAP (0x[0-9A-F]+)u", mem).group(1), 16)
        offset = int(re.search(r"#define FLASH_TEST_OFFSET (0x[0-9A-F]+)u", mem).group(1), 16)
        sector = int(re.search(r"#define FLASH_SECTOR (0x[0-9A-F]+)u", mem).group(1), 16)
        self.assertEqual((start, end), (flash_map + offset, flash_map + offset + sector),
                         "hwtest.ld and test_memory.c name the same scratch sector")
        self.assertEqual(offset % sector, 0, "a whole HyperFlash sector")
        self.assertIn("FLASH_TEST_OFFSET", mem.split("h7_flash_bench_place")[1],
                      "the exec benchmark writes the same sector")

    def test_against_the_board_config(self):
        """As H7-Prototype's tests/test_hwtest.py: the test sector lies past
        slot B and inside the HyperFlash; the image ends where the board's
        layout says it may (bootloader + metadata copy 0)."""
        root = Path(os.environ.get("H7_ROOT", ROOT.parent / "H7-Prototype"))
        config = root / "Bootloader" / "board_config.h"
        if not config.is_file():
            self.skipTest("no H7-Prototype checkout (H7_ROOT)")
        text = config.read_text()
        macro = lambda name: int(re.search(r"#define " + name + r" (0x[0-9A-Fa-f]+)u", text).group(1), 16)
        slot_b_end = macro("BOARD_SLOT_B_BASE") + macro("BOARD_SLOT_B_SIZE")
        self.assertEqual(self.ld_number("__spk_hyperflash_slot_b_end"), slot_b_end)
        self.assertEqual(self.ld_number("__spk_hyperflash_end"), macro("BOARD_HYPERFLASH_BASE") + macro("BOARD_HYPERFLASH_BYTES"))
        self.assertGreaterEqual(self.ld_number("__spk_scratch_start"), slot_b_end)
        origin, length = self.flash_region()
        self.assertEqual(length % macro("BOARD_INTERNAL_SECTOR_BYTES"), 0)
        # What the docs promise stays: metadata copy 1, persist and provisioning.
        for name in ("BOARD_METADATA1_BASE", "BOARD_PERSIST_BASE", "BOARD_PROVISION_BASE"):
            self.assertGreaterEqual(macro(name), origin + length, name)
        self.assertEqual(macro("BOARD_METADATA0_BASE"), 0x08020000)
        self.assertLess(macro("BOARD_METADATA0_BASE"), origin + length, "the docs say metadata copy 0 is erased")

    def test_image_users_follow_the_region(self):
        self.assertIn("__spk_flash_end", (H7_BOARD / "src" / "test_h7.c").read_text())
        self.assertIn("__spk_flash_end", (H7_BOARD / "src" / "bench_port.c").read_text())
        self.assertNotIn("0x08020000", (H7_BOARD / "src" / "test_h7.c").read_text())


class H7Clock(unittest.TestCase):
    def test_pll2_matches_cubemx(self):
        root = Path(os.environ.get("H7_ROOT", ROOT.parent / "H7-Prototype"))
        main = root / "Core" / "Src" / "main.c"
        if not main.is_file():
            self.skipTest("no H7-Prototype checkout (H7_ROOT)")
        cube = dict(re.findall(r"PeriphClkInitStruct\.PLL2\.(PLL2\w+) = (\w+);", main.read_text()))
        port = dict(re.findall(r"c\.PLL2\.(PLL2\w+) = (\w+);", (H7_BOARD / "src" / "port.c").read_text()))
        self.assertTrue(cube)
        self.assertEqual(port, cube)


class TcSkeleton(unittest.TestCase):
    def test_layout_matches_the_board(self):
        mf = load(TC_BOARD)
        self.assertEqual(mf.swd_link_base, 0x20000400)  # BOARD_RAM_SWD_LINK
        ld = (TC_BOARD / "hwtest.ld").read_text()
        self.assertIn("REPORT (rw)  : ORIGIN = 0x20000200", ld)  # BOARD_RAM_HWTEST
        self.assertIn("RAM    (rwx) : ORIGIN = 0x20003000", ld)  # BOARD_RAM_FREE
        root = Path(os.environ.get("TC_ROOT", ROOT.parent / "Thermocouple-prototype"))
        config = root / "Bootloader" / "board_config.h"
        if config.is_file():
            text = config.read_text()
            self.assertIn("BOARD_RAM_HWTEST 0x20000200u", text)
            self.assertIn("BOARD_RAM_SWD_LINK 0x20000400u", text)
            self.assertIn("BOARD_RAM_FREE 0x20003000u", text)


if __name__ == "__main__":
    unittest.main()

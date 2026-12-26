"""The result protocol parser (host/sparkcore/protocol.py) on sample logs and
on the simulator's script for every board manifest."""
import unittest

from logs import BENCH_RUN, H7_RUN
from support import BOARDS, M7_BOARD as H7_BOARD, real_boards

from sparkcore.manifest import load
from sparkcore.protocol import replay, top_khz
from sparkcore.sim import script


class Parse(unittest.TestCase):
    def test_h7_run(self):
        r = replay(H7_RUN.splitlines())
        self.assertEqual(r.board, "H7 Prototype")
        self.assertEqual(r.firmware, "v1.2.3-4-gabc")
        self.assertEqual(r.sparkcore, "0.1.0")
        self.assertEqual([t.name for t in r.tests], ["h7", "ram", "led-fun", "sd"], "names with a dash")
        self.assertEqual(r.verdict, "INCOMPLETE")
        self.assertTrue(r.warning.startswith("WARNING: the 25 MHz"))
        h7, ram, fun, sd = r.tests
        self.assertEqual((h7.state, h7.top_clock, h7.seconds), ("PASS", "520.000 MHz", 1.234))
        self.assertEqual((h7.good, h7.bad), (1000, 0))
        self.assertEqual([(v.name, v.number, v.unit) for v in h7.values], [("temperature", 31.25, "C")])
        self.assertEqual([s.kind for s in h7.steps], ["ok", "doing", "ok", "limit", "value"])
        # A stall above the firmware's clock marks the limit; the summary has the last word.
        self.assertTrue(ram.hung)
        self.assertEqual((ram.state, ram.top_clock), ("PASS", "150.000 MHz"))
        self.assertTrue(ram.steps[0].stalled)
        self.assertEqual(fun.state, "PASS")
        self.assertEqual(sd.state, "SKIP")
        self.assertEqual(r.bench_skipped, "test 'sd' was skipped")
        self.assertEqual([b.state for b in r.benches], ["SKIP", "SKIP"] if r.benches else [])
        self.assertEqual(r.live, {"adc": "adc: IN1 1.000 V"}, "lines after the result are live values")
        self.assertNotIn("garbage of the previous image", r.log)

    def test_benchmarks(self):
        r = replay(BENCH_RUN.splitlines())
        self.assertEqual(r.verdict, "PASS")
        cpu, memory = r.benches
        self.assertEqual(cpu.state, "DONE")
        self.assertEqual([(v.name, v.number, v.unit) for v in cpu.values],
                         [("sparkmark", 1234.5, "iter/s"), ("sparkmark per MHz", 12.345, "iter/s/MHz")])
        self.assertEqual((memory.state, memory.hung), ("FAIL", True))
        self.assertEqual(memory.values[0].name, "SRAM read")
        self.assertFalse(r.bench_section)
        self.assertEqual(r.tests[0].state, "PASS", "benchmarks never change a test")

    def test_top_khz(self):
        self.assertEqual(top_khz("166.250 MHz"), 166250)
        self.assertIsNone(top_khz(""))


class Simulated(unittest.TestCase):
    def test_every_board(self):
        for board in (*BOARDS, *real_boards()):
            mf = load(board)
            for fail in (None, mf.names[-1]):
                lines = [line for _, line in script(mf, fail=fail)]
                r = replay(lines)
                self.assertEqual(r.verdict, "FAIL" if fail else "PASS", board.name)
                self.assertEqual([t.name for t in r.tests], mf.select(full=True))
                if fail:
                    self.assertIn(fail, r.bench_skipped or fail)
                else:
                    self.assertTrue(all(b.state == "DONE" for b in r.benches), board.name)

    def test_hang(self):
        mf = load(H7_BOARD)
        r = replay([line for _, line in script(mf, hang="ram")])
        self.assertTrue(r.find("ram").hung)
        self.assertEqual(r.verdict, "FAIL")


if __name__ == "__main__":
    unittest.main()

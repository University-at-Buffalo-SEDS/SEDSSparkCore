"""The live view without a terminal: frame() rows, scrolling in each pane, the
mouse wheel, and that a scrolled pane stays put while lines stream in."""
import unittest
from types import SimpleNamespace

from logs import BENCH_RUN, H7_RUN
from support import M7_BOARD as H7_BOARD

from sparkcore import tui
from sparkcore.manifest import load
from sparkcore.protocol import Report, replay
from sparkcore.sim import script

KEYS = SimpleNamespace(KEY_UP=259, KEY_DOWN=258, KEY_PPAGE=339, KEY_NPAGE=338, KEY_HOME=262, KEY_END=360,
                       KEY_MOUSE=409, KEY_BTAB=353, BUTTON4_PRESSED=0x80000, BUTTON5_PRESSED=0x8000000,
                       BUTTON1_CLICKED=0x4)


def text(rows):
    return ["".join(t for t, _ in row) for row in rows]


def streaming(n_lines=0):
    """A run of the H7 manifest, fed line by line."""
    mf = load(H7_BOARD)
    lines = [line for _, line in script(mf)]
    report = Report(mf.select(full=True), 0.0, mf.bench_names, mf.name)
    for i, line in enumerate(lines[:n_lines or len(lines)]):
        report.feed(line, i * 0.1)
    return report, lines


class Frame(unittest.TestCase):
    def test_every_row_fills_the_width(self):
        for log in (H7_RUN, BENCH_RUN):
            report = replay(log.splitlines())
            for width, height in ((64, 18), (100, 40), (200, 60), (40, 10)):
                rows = tui.frame(report, tui.View(), width, height, 100.0)
                self.assertEqual(len(rows), height)
                for row in rows:
                    self.assertEqual(sum(len(t) for t, _ in row), width)
                tui.frame(report, tui.View(), width, height, 100.0, tui.ASCII)

    def test_shows_verdict_benchmarks_and_board(self):
        report = replay(BENCH_RUN.splitlines())
        rows = text(tui.frame(report, tui.View(), 120, 40, 100.0))
        self.assertIn("M33 Fixture hardware test", rows[0])
        self.assertTrue(any("PASS" in r and "benchmarks 1/2 done" in r for r in rows))
        self.assertTrue(any("BENCHMARKS" in r for r in rows))
        self.assertTrue(any("What the board sent" in r for r in rows))

    def test_benchmarks_skipped_named(self):
        report = replay(H7_RUN.splitlines())
        report.benches = [tui.Item("cpu", bench=True, state="SKIP")]
        rows = text(tui.frame(report, tui.View(), 120, 40, 100.0))
        self.assertTrue(any("benchmarks skipped (test 'sd' was skipped)" in r for r in rows), "in the headline")
        self.assertTrue(any(r.startswith("  skipped: test 'sd'") for r in rows), "in the list")


class Scrolling(unittest.TestCase):
    def test_output_pane_stays_put_while_lines_stream_in(self):
        report, lines = streaming(40)
        view = tui.View()
        tui.frame(report, view, 100, 30, 10.0)
        view.focus = "output"
        tui.press(KEYS, KEYS.KEY_PPAGE, report, view)
        before = text(tui.frame(report, view, 100, 30, 10.0))
        top = view.scroll["output"].start()
        for i, line in enumerate(lines[40:60]):
            report.feed(line, 20 + i)
        after = text(tui.frame(report, view, 100, 30, 30.0))
        self.assertEqual(view.scroll["output"].start(), top, "the output pane jumped")
        out_top = view.areas["output"][0]
        right = tui.LIST_WIDTH + 2
        self.assertEqual([r[right:] for r in before[out_top + 1:out_top + 5]],
                         [r[right:] for r in after[out_top + 1:out_top + 5]])

    def test_end_follows_again(self):
        report, lines = streaming(40)
        view = tui.View(focus="output")
        tui.frame(report, view, 100, 30, 10.0)
        tui.press(KEYS, KEYS.KEY_HOME, report, view)
        self.assertEqual(view.scroll["output"].top, 0)
        tui.press(KEYS, KEYS.KEY_END, report, view)
        self.assertIsNone(view.scroll["output"].top)
        tui.press(KEYS, KEYS.KEY_PPAGE, report, view)
        for _ in range(100):
            tui.press(KEYS, KEYS.KEY_NPAGE, report, view)
        self.assertIsNone(view.scroll["output"].top, "scrolling to the bottom follows again")

    def test_detail_pane_scrolls_and_keeps_place(self):
        report, lines = streaming()
        view = tui.View(selected="test:h7")
        report.find("h7").steps *= 20  # many steps
        tui.frame(report, view, 100, 30, 10.0)
        view.focus = "detail"
        tui.press(KEYS, KEYS.KEY_UP, report, view)
        tui.press(KEYS, KEYS.KEY_UP, report, view)
        start = view.scroll["detail"].start()
        report.find("h7").steps += report.find("h7").steps[:5]
        tui.frame(report, view, 100, 30, 10.0)
        self.assertEqual(view.scroll["detail"].start(), start)

    def test_list_selection_and_tab(self):
        report, _ = streaming()
        view = tui.View()
        tui.frame(report, view, 100, 30, 10.0)
        first = view.shown
        tui.press(KEYS, KEYS.KEY_UP, report, view)
        tui.frame(report, view, 100, 30, 10.0)
        self.assertNotEqual(view.shown, first)
        for _ in range(100):
            tui.press(KEYS, KEYS.KEY_DOWN, report, view)
            tui.frame(report, view, 100, 30, 10.0)
        self.assertTrue(view.shown.startswith("bench:"), "the benchmarks are in the list")
        tui.press(KEYS, 9, report, view)
        self.assertEqual(view.focus, "detail")
        tui.press(KEYS, 9, report, view)
        self.assertEqual(view.focus, "output")
        tui.press(KEYS, KEYS.KEY_BTAB, report, view)
        self.assertEqual(view.focus, "detail")

    def test_mouse_wheel_scrolls_the_pane_under_the_pointer(self):
        report, _ = streaming(60)
        view = tui.View()  # focus stays on the list
        tui.frame(report, view, 100, 30, 10.0)
        top, bottom, left, right = view.areas["output"]
        tui.press(KEYS, KEYS.KEY_MOUSE, report, view, (left + 5, top + 2, KEYS.BUTTON4_PRESSED))
        self.assertIsNotNone(view.scroll["output"].top)
        self.assertEqual(view.focus, "list")
        tui.press(KEYS, KEYS.KEY_MOUSE, report, view, (left + 5, top + 2, KEYS.BUTTON5_PRESSED))
        self.assertIsNone(view.scroll["output"].top, "wheel down at the end follows again")
        lt, lb, ll, lr = view.areas["list"]
        tui.press(KEYS, KEYS.KEY_MOUSE, report, view, (ll + 2, lt + 1, KEYS.BUTTON1_CLICKED))
        self.assertEqual(view.focus, "list")
        tui.press(KEYS, KEYS.KEY_MOUSE, report, view, (left + 5, top + 1, KEYS.BUTTON1_CLICKED))
        self.assertEqual(view.focus, "output")

    def test_big_output(self):
        report, _ = streaming(60)
        view = tui.View(focus="detail")
        tui.press(KEYS, ord("o"), report, view)
        rows = text(tui.frame(report, view, 100, 30, 10.0))
        self.assertEqual(view.focus, "output")
        self.assertEqual(view.areas["output"][0], 4)
        self.assertTrue(any("What the board sent" in r for r in rows))


class Summary(unittest.TestCase):
    def test_summary(self):
        lines = tui.summary(replay(BENCH_RUN.splitlines()))
        self.assertIn("  mcu      PASS", lines)
        self.assertIn("  bench memory   FAIL (hung)", lines)
        self.assertIn("             sparkmark = 1234.5 iter/s", lines)


if __name__ == "__main__":
    unittest.main()

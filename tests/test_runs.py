"""Saved runs: text + JSON, reopened and compared (host/sparkcore/runs.py), and
the command line around them."""
import contextlib
import datetime
import io
import json
import tempfile
import unittest
from pathlib import Path

from logs import BENCH_RUN, H7_RUN
from support import M7_BOARD as H7_BOARD, M33_BOARD as TC_BOARD

from sparkcore import cli, runs
from sparkcore.manifest import load
from sparkcore.protocol import replay

WHEN = datetime.datetime(2026, 12, 17, 12, 0, 0, tzinfo=datetime.timezone.utc)


class SaveAndLoad(unittest.TestCase):
    def test_record_has_everything(self):
        rec = runs.record(replay(H7_RUN.splitlines()), load(H7_BOARD), WHEN, link="SWD")
        self.assertEqual((rec["board"], rec["firmware"], rec["sparkcore"]), ("H7 Prototype", "v1.2.3-4-gabc", "0.1.0"))
        self.assertEqual(rec["date"], "2026-12-17T12:00:00+00:00")
        self.assertEqual(rec["verdict"], "INCOMPLETE")
        h7 = rec["tests"][0]
        self.assertEqual(h7["passed_up_to"], "520.000 MHz")
        self.assertEqual(h7["sweep"]["max"], 550000)
        self.assertEqual(h7["values"], [{"name": "temperature", "value": 31.25, "unit": "C"}])
        self.assertTrue(h7["limits"][0].startswith("550 MHz needs CPUFREQ_BOOST"))
        self.assertEqual(h7["memory_words"], {"good": 1000, "bad": 0})
        self.assertEqual(rec["benchmarks_skipped"], "test 'sd' was skipped")
        self.assertEqual(rec["lines"][0], "HWTEST START: H7 Prototype hardware test, 4 test(s): h7 ram led-fun sd")
        json.dumps(rec)

    def test_save_load_reopen(self):
        rec = runs.record(replay(BENCH_RUN.splitlines()), load(TC_BOARD), WHEN)
        with tempfile.TemporaryDirectory() as directory:
            json_path, text_path = runs.save(rec, directory)
            again, _ = runs.save(rec, directory)
            self.assertNotEqual(json_path, again, "a second save does not overwrite the first")
            self.assertEqual(runs.load(json_path), rec)
            readable = text_path.read_text()
            for needle in ("M33 Fixture hardware test: PASS", "firmware   abc", "sparkmark = 1234.5 iter/s",
                           "memory   FAIL (hung)", "What the board sent", "ok    device ID 0x455"):
                self.assertIn(needle, readable)
            report = runs.reopen(runs.load(json_path))
            self.assertEqual(report.verdict, "PASS")
            self.assertEqual(report.benches[0].values[0].number, 1234.5)

    def test_compare(self):
        mf = load(H7_BOARD)
        a = runs.record(replay(H7_RUN.splitlines()), mf, WHEN)
        b_log = H7_RUN.replace("passed up to 150.000 MHz", "passed up to 166.250 MHz").replace("31.250 C", "35.000 C")
        b_log = b_log.replace("  ok    show done", "  warn  one LED is dim\n  ok    show done")
        b = runs.record(replay(b_log.splitlines()), mf, WHEN)
        out = "\n".join(runs.compare(a, b))
        self.assertIn("PASS to 150.000 MHz", out)
        self.assertIn("PASS to 166.250 MHz", out)
        self.assertIn("<- changed", out)
        self.assertIn("temperature: 31.25 -> 35 C  +12.0%", out)
        self.assertIn("new warning: one LED is dim", out)
        c = runs.record(replay(BENCH_RUN.splitlines()), load(TC_BOARD), WHEN)
        out = "\n".join(runs.compare(c, c))
        self.assertIn("sparkmark: 1234.5 -> 1234.5 iter/s  +0.0%", out)
        self.assertNotIn("<- changed", out)


class CommandLine(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def test_parse_view_compare(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory, "capture.log")
            log.write_text(H7_RUN)
            code, out = self.run_cli("parse", "--board", str(H7_BOARD), str(log), "--runs", directory)
            self.assertEqual(code, 3, out)  # INCOMPLETE
            saved = sorted(Path(directory).glob("*.json"))
            self.assertEqual(len(saved), 1)
            code, out = self.run_cli("view", "--text", str(saved[0]))
            self.assertIn("H7 Prototype hardware test: INCOMPLETE", out)
            code, out = self.run_cli("compare", str(saved[0]), str(saved[0]))
            self.assertEqual(code, 0)
            self.assertIn("A: H7 Prototype", out)

    def test_sim_plain(self):
        with tempfile.TemporaryDirectory() as directory:
            code, out = self.run_cli("sim", "--board", str(H7_BOARD), "--plain", "--speed", "1000", "--fail", "can",
                                     "--save", "--runs", directory)
            self.assertEqual(code, 1)
            self.assertIn("HWTEST BENCH SKIPPED: test 'can' failed", out)
            self.assertEqual(len(list(Path(directory).glob("*.txt"))), 1)

    def test_flash_never_option_bytes(self):
        cmd = cli.programmer_command("cli", "port=SWD mode=UR", "x.bin", 0x08000000)
        self.assertEqual(cmd, ["cli", "-c", "port=SWD", "mode=UR", "-w", "x.bin", "0x08000000", "-v", "-rst"])
        for bad in ("port=SWD -ob nSWBOOT0=0", "port=SWD -OB CPUFREQ_BOOST=1", "port=SWD -rdu", "port=SWD -e all",
                    "port=SWD --erase all"):
            with self.assertRaises(ValueError):
                cli.programmer_command("cli", bad, "x.bin", 0x08000000)

    def test_partial_run_files(self):
        """Well-formed JSON that is not a whole run: a clear error, no traceback."""
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory, "capture.log")
            log.write_text(H7_RUN)
            self.run_cli("parse", "--board", str(H7_BOARD), str(log), "--runs", directory)
            good = json.loads(sorted(Path(directory).glob("*.json"))[0].read_text())
            cases = {"list": [1, 2], "text": "run", "null": None, "old": dict(good, format=0)}
            for key in ("verdict", "date", "tests", "board"):
                cases["no-" + key] = {k: v for k, v in good.items() if k != key}
            cases["bad-test"] = dict(good, tests=[{"name": "h7"}])
            cases["bad-value"] = dict(good, tests=[dict(good["tests"][0], values=[{"name": "x"}])])
            for name, content in cases.items():
                path = Path(directory, name + ".bad")
                path.write_text(json.dumps(content))
                for argv in (("view", "--text", str(path)), ("compare", str(path), str(path))):
                    code, out = self.run_cli(*argv)
                    self.assertNotEqual(code, 0, (name, argv))
                    self.assertNotIn("Traceback", out, (name, argv))
                    self.assertIn(str(path), out, (name, argv))
            Path(directory, "broken.bad").write_text("{")
            code, out = self.run_cli("view", "--text", str(Path(directory, "broken.bad")))
            self.assertNotEqual(code, 0)
            self.assertIn("not a readable run file", out)

    def test_unknown_test(self):
        code, out = self.run_cli("run", "--board", str(H7_BOARD), "nope", "--plain")
        self.assertEqual(code, 2)
        self.assertIn("unknown test(s) nope", out)


if __name__ == "__main__":
    unittest.main()

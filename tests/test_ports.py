"""Ports against their manifests (host/sparkcore/board.py): every test in
board.json has its function, only SparkCore's benchmarks, selections that name
real tests; the fixtures compile against SparkCore's headers; and the shared
board command (options, selection, host tool command, exit codes) that board
repositories' tools/hwtest.py hand over to.

The fixtures (tests/fixtures/ports) are always checked; real board
repositories when SPARKCORE_BOARDS names them. Board-specific checks (sweep
tables, flash layout, clocks against CubeMX) are in each board's own tests."""
import argparse
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import BOARDS, CC, M7_BOARD, M33_BOARD, ROOT, real_boards

from sparkcore import board as board_mod
from sparkcore.manifest import load, parse


class Manifests(unittest.TestCase):
    def test_fixtures(self):
        for board in BOARDS:
            self.assertEqual(board_mod.port_problems(board), [], board.name)

    def test_board_repositories(self):
        boards = real_boards()
        if not boards:
            self.skipTest("set SPARKCORE_BOARDS to check board repositories")
        for board in boards:
            self.assertEqual(board_mod.port_problems(board), [], board)

    def test_a_missing_function_is_found(self):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            data = json.loads((M33_BOARD / "board.json").read_text())
            data["benchmarks"].append({"name": "coremark"})
            (d / "board.json").write_text(json.dumps(data))
            (d / "tests.c").write_text("void test_mcu_run(void) {}\n")
            problems = "\n".join(board_mod.port_problems(d))
            self.assertIn("test_lse_run", problems)
            self.assertIn("test_input_live", problems)
            self.assertIn("'coremark'", problems)

    def test_known_benchmarks(self):
        self.assertEqual(set(board_mod.known_benchmarks()),
                         {"cpu", "memory", "crypto", "math", "irq", "dma", "adc", "storage", "frame"})

    @unittest.skipUnless(CC, "no host C compiler")
    def test_fixtures_compile(self):
        for board in BOARDS:
            for source in (board / "src").glob("*.c"):
                r = subprocess.run([CC, "-fsyntax-only", "-std=c11", "-Wall", "-Wextra", "-Werror",
                                    f"-I{ROOT / 'core' / 'include'}", f"-I{ROOT / 'bench' / 'include'}", str(source)],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)


class Selections(unittest.TestCase):
    def test_named_selection(self):
        mf = load(M7_BOARD)
        every = mf.select(everything=True)
        self.assertIn("sd", every)
        self.assertEqual(mf.select_named("all-sdmmc"), [n for n in every if n != "sd"])
        self.assertEqual(mf.select_named("all-no-sd"), mf.select_named("all-sdmmc"))
        with self.assertRaises(ValueError):
            mf.select_named("nope")

    def test_bad_selections_are_refused(self):
        base = json.loads((M33_BOARD / "board.json").read_text())
        for sel in ({"name": "x", "exclude": ["nope"]}, {"name": "x", "base": "some"}, {"name": "mcu"},
                    {"name": "all"}):
            with self.assertRaises(ValueError, msg=sel):
                parse(dict(base, selections=[sel]))


class BoardCommand(unittest.TestCase):
    def setUp(self):
        self.board = board_mod.BoardTests(M7_BOARD, ROOT)
        self.parser = argparse.ArgumentParser(prog="hwtest")
        self.board.add_arguments(self.parser)

    def chosen(self, *argv):
        return self.board.chosen(self.parser.parse_args(list(argv)))

    def test_every_option(self):
        text = self.parser.format_help()
        for test in self.board.tests:
            self.assertIn(f"--{test.name}", text)
        for option in ("--all", "--all-sdmmc", "--all-no-sd", "--full", "--bench", "--all-bench", "--no-tui",
                       "--follow"):
            self.assertIn(option, text)

    def test_help_text(self):
        """--full names the optional hardware, an only-by-name note is said once, and benchmark
        helps join without a stray full stop."""
        actions = {a.dest: a.help for a in self.parser._actions}
        self.assertTrue(actions["full"].endswith("and an SD card"), actions["full"])
        self.assertEqual(actions["hw_led_fun"].lower().count("only when"), 1, actions["hw_led_fun"])
        self.assertNotIn(".;", actions["bench"])
        self.assertIn("cpu: ", actions["bench"])

    def test_selection(self):
        mf = self.board.manifest
        self.assertEqual(self.chosen("--sd", "--h7"), (["h7", "sd"], []))  # manifest order
        names, _ = self.chosen("--all")
        self.assertEqual([n for n in mf.names if n not in names], ["led-fun", "usb", "uart"])
        self.assertEqual(self.chosen("--all-sdmmc")[0], [n for n in names if n != "sd"])
        self.assertEqual(self.chosen("--all-no-sd", "--sd")[0], names)
        self.assertEqual(self.chosen("--full")[0], [n for n in mf.names if n != "led-fun"])
        self.assertEqual(self.chosen("--led-fun")[0], ["led-fun"])
        self.assertEqual(self.chosen("--h7", "--all-bench")[1], mf.bench_names)
        self.assertEqual(self.chosen("--h7", "--bench", "math", "cpu")[1], ["cpu", "math"])
        self.assertEqual(self.chosen()[0], [])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.parser.parse_args(["--bench", "coremark"])

    def test_needs(self):
        self.assertEqual(self.board.needs(["uart", "ram"]), ["uart: a loop-back jumper"])

    def test_run_command(self):
        runs = Path("/tmp/runs")
        cmd = self.board.run_command(["h7", "ram"], ["cpu"], runs, python="py", connect="port=SWD sn=1", plain=True)
        self.assertEqual(cmd, ["py", str(ROOT / "tools" / "sparkcore.py"), "run", "--board", str(M7_BOARD), "h7", "ram",
                               "--runs", str(runs), "--bench", "cpu", "--connect", "port=SWD sn=1", "--plain"])
        cmd = self.board.run_command(["h7"], [], runs, python="py", uart="/dev/ttyACM0", connect="x", follow=True)
        self.assertEqual(cmd[-3:], ["--uart", "/dev/ttyACM0", "--follow"])
        self.assertNotIn("--connect", cmd)

    def test_the_command_is_accepted_by_the_host_tool(self):
        """What run_command builds parses in sparkcore.py run (no board needed)."""
        from sparkcore import cli
        cmd = self.board.run_command(["h7"], ["cpu"], Path("runs"), python="py", plain=True, follow=True)
        args = cli.parser().parse_args(cmd[2:])
        self.assertEqual((args.command, args.tests, args.bench, args.plain), ("run", ["h7"], ["cpu"], True))

    def test_host_tool_selections(self):
        from sparkcore import cli
        mf = self.board.manifest
        args = cli.parser().parse_args(["run", "--board", str(M7_BOARD), "--select", "all-sdmmc", "sd"])
        self.assertEqual(cli._chosen(mf, args), mf.select(everything=True))
        args = cli.parser().parse_args(["run", "--board", str(M7_BOARD), "--select", "all-no-sd"])
        self.assertNotIn("sd", cli._chosen(mf, args))

    def test_verdicts(self):
        self.assertEqual([self.board.verdict(c) for c in (0, 1, 3, 4, 2)], ["PASS", "FAIL", "INCOMPLETE", None, None])
        self.assertEqual(board_mod.NO_VERDICT, 4)

    def test_board_file_or_folder(self):
        self.assertEqual(board_mod.BoardTests(M7_BOARD / "board.json").board_dir, M7_BOARD)


class BoardShim(unittest.TestCase):
    """tools/board_hwtest.py.example, as a board repository uses it."""

    def test_in_a_board_repository(self):
        import importlib.util
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            # Resolved: the shim resolves its own path, and the temporary folder can sit behind a
            # symlink (macOS: TMPDIR under /var, which is /private/var).
            repo = Path(directory).resolve()
            shutil.copytree(M33_BOARD, repo / "HwTest")
            (repo / "tools").mkdir()
            shutil.copy(ROOT / "tools" / "board_hwtest.py.example", repo / "tools" / "hwtest.py")
            (repo / "cmake").mkdir()
            fetch = (ROOT / "cmake" / "sparkcore_fetch.cmake.example").read_text()
            (repo / "cmake" / "sparkcore_fetch.cmake").write_text(fetch.replace("0" * 40, "ab" * 20))
            spec = importlib.util.spec_from_file_location("board_hwtest_example", repo / "tools" / "hwtest.py")
            shim = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(shim)
            self.assertEqual(shim.pinned_ref(), "ab" * 20)
            self.assertEqual(shim.cache_dir(), repo / ".deps" / ("sparkcore-" + "ab" * 20))
            with mock.patch.dict(os.environ, {"SPARKCORE_DIR": ""}), self.assertRaises(LookupError):
                shim.find_sparkcore(fetch=False)
            with self.assertRaises(LookupError):
                shim.find_sparkcore(repo)  # not a SparkCore checkout
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                board = shim.board(ROOT)
            self.assertEqual(board.names, load(M33_BOARD).names)
            self.assertEqual(board.sparkcore_dir, ROOT)
            self.assertEqual(board.port_problems(), [])
            # An override is announced, with whether it is the pinned commit.
            self.assertIn(f"SparkCore from --sparkcore: {ROOT}, not the pinned abababababab", err.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as quiet:
                shim.find_sparkcore(ROOT, quiet=True)
            self.assertEqual(quiet.getvalue(), "")

            help_text = shim.offline_help()  # -h before SparkCore is here
            for test in load(M33_BOARD).tests:
                self.assertIn(f"--{test.name}", help_text)
            self.assertIn("abababababab is not here yet", help_text)

            # The cache is used only at exactly the pinned commit.
            cache = shim.cache_dir()
            for part in ("host/sparkcore/board.py", "cmake/sparkcore.cmake"):
                (cache / part).parent.mkdir(parents=True, exist_ok=True)
                (cache / part).write_text("")
            git = ["git", "-C", str(cache), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "add", "-A"], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
            with mock.patch.dict(os.environ, {"SPARKCORE_DIR": ""}), \
                    self.assertRaisesRegex(LookupError, "not at the pinned commit"):
                shim.find_sparkcore(fetch=False)
            head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
            (repo / "cmake" / "sparkcore_fetch.cmake").write_text(fetch.replace("0" * 40, head))
            cache.rename(shim.cache_dir())
            with mock.patch.dict(os.environ, {"SPARKCORE_DIR": ""}):
                self.assertEqual(shim.find_sparkcore(fetch=False), shim.cache_dir())

    def test_behind_a_symlinked_temporary_folder(self):
        """The same with the temporary folder reached through a symlink, as macOS's default TMPDIR is."""
        with tempfile.TemporaryDirectory() as directory:
            target, link = Path(directory, "target"), Path(directory, "link")
            target.mkdir()
            link.symlink_to(target, target_is_directory=True)
            with mock.patch.object(tempfile, "tempdir", str(link)):
                self.test_in_a_board_repository()


if __name__ == "__main__":
    unittest.main()

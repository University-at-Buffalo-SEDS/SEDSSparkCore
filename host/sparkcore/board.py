"""The hardware-test command of a board repository, shared (docs/host-tools.md,
"In a board repository").

A board's own tool (H7-Prototype's and Thermocouple-prototype's
tools/hwtest.py) only finds SparkCore and hands over its board.json; the
options, the test selection, the needs warnings, the host tool command line and
the exit codes all come from here, so every board offers the same:

    --all, --full, the board's named selections (board.json "selections",
    e.g. --all-sdmmc), one --<test> per test, --bench NAME..., --all-bench,
    --no-tui, --follow

The board keeps what is about its hardware: building the image, programming it
and its own checks before that."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable, Optional

from .manifest import Manifest, load
from .monitor import EXIT_CODES

ROOT = Path(__file__).resolve().parents[2]
NO_VERDICT = 4  # the host tool saw no HWTEST RESULT line
VERDICTS = {code: verdict for verdict, code in EXIT_CODES.items()}


def _dest(name: str) -> str:
    return name.replace("-", "_")


class BoardTests:
    """board_dir: the folder with board.json and the test sources."""

    NO_VERDICT = NO_VERDICT

    def __init__(self, board_dir, sparkcore_dir: Optional[Path] = None, dest_prefix: str = "hw_"):
        self.board_dir = Path(board_dir)
        if self.board_dir.is_file():
            self.board_dir = self.board_dir.parent
        self.manifest: Manifest = load(self.board_dir)
        self.sparkcore_dir = Path(sparkcore_dir) if sparkcore_dir else ROOT
        self.prefix = dest_prefix

    # ---------------------------------------------------------------- the lists
    @property
    def tests(self):
        return self.manifest.tests

    @property
    def names(self) -> list[str]:
        return self.manifest.names

    @property
    def benches(self):
        return self.manifest.benchmarks

    @property
    def bench_names(self) -> list[str]:
        return self.manifest.bench_names

    def needs(self, names: Iterable[str]) -> list[str]:
        return self.manifest.needs(names)

    # ---------------------------------------------------------------- options
    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        mf = self.manifest
        tests = parser.add_argument_group("tests (board.json)")
        tests.add_argument("--all", action="store_true",
                           help="every test that needs no wiring: " + ", ".join(mf.select(everything=True)))
        for sel in mf.selections:
            base = "--all" if sel.base == "all" else "--full"
            text = sel.help or f"as {base} without {', '.join(sel.exclude)}"
            tests.add_argument(*(f"--{n}" for n in (sel.name, *sel.aliases)), dest=f"select_{_dest(sel.name)}",
                               action="store_true", help=text)
        wired = mf.needs(mf.names)
        optional = [t.optional_hardware for t in mf.tests if t.optional_hardware]
        full = "every test, also those that need wiring" + (": " + "; ".join(wired) if wired else "")
        if optional:  # skipped (INCOMPLETE) without it
            full += ("; and " if wired else ": with ") + " and ".join(optional)
        tests.add_argument("--full", action="store_true", help=full)
        for test in mf.tests:
            text = test.help or test.what
            if test.needs:
                text += f" Needs {test.needs}."
            if test.only_by_name and "only when" not in text.lower():
                text += " Only when named."
            tests.add_argument(f"--{test.name}", dest=self.prefix + _dest(test.name), action="store_true", help=text)
        bench = parser.add_argument_group("benchmarks (run only when every chosen test passed)")
        bench.add_argument("--bench", nargs="+", choices=mf.bench_names, metavar="NAME",
                           help="; ".join(f"{b.name}: {b.help.rstrip('.')}"
                                          + (f" (needs the {b.requires} test)" if b.requires else "")
                                          for b in mf.benchmarks) or "this board has none")
        bench.add_argument("--all-bench", action="store_true", help="every benchmark of the board")
        report = parser.add_argument_group("report")
        report.add_argument("--no-tui", action="store_true",
                            help="print the board's text and exit with the result, instead of the live view; "
                                 "automatic when the output is not a terminal")
        report.add_argument("--follow", action="store_true",
                            help="with --no-tui: keep printing after the result (live values) until Ctrl-C")

    def chosen(self, args: argparse.Namespace) -> tuple[list[str], list[str]]:
        """The tests (manifest order) and benchmarks the options ask for."""
        mf = self.manifest
        wanted = [name for name in mf.names if getattr(args, self.prefix + _dest(name), False)]
        picked = set(mf.select(wanted, getattr(args, "all", False), getattr(args, "full", False)))
        for sel in mf.selections:
            if getattr(args, f"select_{_dest(sel.name)}", False):
                picked |= set(mf.select_named(sel.name))
        names = [name for name in mf.names if name in picked]
        benches = mf.select_benches(getattr(args, "bench", None) or [], getattr(args, "all_bench", False))
        return names, benches

    # ---------------------------------------------------------------- the host tool
    def tool(self) -> Path:
        return self.sparkcore_dir / "tools" / "sparkcore.py"

    def run_command(self, names: list[str], benches: list[str], runs: Path, *, python: str = sys.executable,
                    uart: Optional[str] = None, connect: str = "", plain: bool = False,
                    follow: bool = False) -> list[str]:
        """SparkCore's `run`: resets the board (SWD, or the board's RESET button
        on a UART), shows the run live or as plain text and saves it as text and
        JSON under runs/."""
        cmd = [python, str(self.tool()), "run", "--board", str(self.board_dir), *names, "--runs", str(runs)]
        if benches:
            cmd += ["--bench", *benches]
        if uart:
            cmd += ["--uart", uart]
        elif connect:
            cmd += ["--connect", connect]
        if plain:
            cmd.append("--plain")
        if follow:
            cmd.append("--follow")
        return cmd

    def compare_hint(self, runs: Path) -> str:
        return f"{self.tool()} compare {runs}/<a>.json {runs}/<b>.json"

    @staticmethod
    def verdict(code: int) -> Optional[str]:
        """PASS, FAIL or INCOMPLETE for the host tool's exit code; None for no verdict
        (NO_VERDICT) or a usage error."""
        return VERDICTS.get(code)

    # ---------------------------------------------------------------- port checks
    def port_problems(self) -> list[str]:
        """What a port must have for its manifest (docs/porting.md): every test's
        test_<name>_run() (and _live() for live tests) in the board's C sources,
        only benchmarks SparkCore has, and a bus only for a test that exists."""
        return port_problems(self.board_dir)


def known_benchmarks(sparkcore_dir: Path = ROOT) -> list[str]:
    cmake = (Path(sparkcore_dir) / "cmake" / "sparkcore.cmake").read_text()
    return re.search(r"set\(SPARKCORE_KNOWN_BENCHMARKS ([^)]*)\)", cmake).group(1).split()


def board_sources(board_dir: Path) -> str:
    skip = {"build", "runs", ".git"}
    return "\n".join(p.read_text(errors="replace") for p in sorted(Path(board_dir).rglob("*.c"))
                     if not skip & set(p.relative_to(board_dir).parts))


def port_problems(board_dir, sparkcore_dir: Path = ROOT) -> list[str]:
    board_dir = Path(board_dir)
    mf = load(board_dir)
    src = board_sources(board_dir)
    problems = []
    for test in mf.tests:
        cname = _dest(test.name)
        if not re.search(r"\bvoid test_" + cname + r"_run\(void\)\s*\{", src):
            problems.append(f"{mf.name}: no void test_{cname}_run(void) for test '{test.name}'")
        if test.live and not re.search(r"\bvoid test_" + cname + r"_live\(void\)\s*\{", src):
            problems.append(f"{mf.name}: test '{test.name}' is live but has no test_{cname}_live(void)")
    known = known_benchmarks(sparkcore_dir)
    for name in mf.bench_names:
        if name not in known:
            problems.append(f"{mf.name}: benchmark '{name}' is not one of SparkCore's: {' '.join(known)}")
    return problems

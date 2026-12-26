"""sparkcore.py: build, flash, run, view and compare hardware test runs of a
SparkCore board (docs/host-tools.md).

    sparkcore.py run     --board ../H7-Prototype/HwTest --all [--select all-sdmmc] [--bench cpu | --all-bench]
    sparkcore.py view    runs/H7-Prototype-....json
    sparkcore.py compare runs/a.json runs/b.json
    sparkcore.py parse   --board ../H7-Prototype/HwTest capture.log
    sparkcore.py sim     --board ../Thermocouple-prototype/HwTest [--fail adc]
    sparkcore.py build   --board <board>/HwTest -B build/hwtest h7 ram -- -DCMAKE_TOOLCHAIN_FILE=...
    sparkcore.py flash   --board <board>/HwTest build/hwtest/H7-HwTest.bin

A board is the folder with its board.json (in the board's repository, usually
HwTest/); a board repository's ./build.py hwtest wraps these commands.

Reporting goes over SWD by default (an ST-Link V2 has no UART); --uart DEV
uses a serial port instead. Every run is saved as text and JSON (--runs)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import manifest as manifest_mod
from . import runs, tui
from .monitor import exit_code, monitor
from .protocol import replay
from .sim import SimPort, script

PROGRAMMER = ("STM32_Programmer_CLI", "STM32ProgrammerCLI")
FORBIDDEN_PROGRAMMER_ARGS = ("-ob", "-OB", "--optionbytes", "-rdu", "-lockRDP", "-unlockRDP", "-e", "--erase")


def _manifest(args):
    return manifest_mod.load(args.board)


def _save(report, mf, args, link: str) -> None:
    rec = runs.record(report, mf, host=os.uname().nodename if hasattr(os, "uname") else "", link=link)
    json_path, text_path = runs.save(rec, args.runs)
    print(f"saved {text_path}\n      {json_path}")


def _chosen(mf, args) -> list[str]:
    """Named tests, --all/--full and the board.json selections (--select), in manifest order."""
    picked = set(mf.select(args.tests, args.all, args.full, getattr(args, "without", ())))
    for name in args.select:
        picked |= set(mf.select_named(name))
    return [name for name in mf.names if name in picked]


def cmd_run(args) -> int:
    mf = _manifest(args)
    names = _chosen(mf, args)
    benches = mf.select_benches(args.bench, args.all_bench)
    if not names:
        print("choose tests: names, --all (no wiring needed) or --full", file=sys.stderr)
        return 2
    for need in mf.needs(names):
        print(f"needs  {need}")
    if mf.power_note:
        print(mf.power_note)
    print("The image on the board must have been built with these tests"
          + (" and benchmarks" if benches else "") + " (build, then flash).")
    from .link import open_swd, open_uart

    if args.uart:
        port = open_uart(args.uart, mf.uart_baud)
        link, reset = f"UART {args.uart}", (lambda: print("Press the board's RESET button now."))
        manual = True
    else:
        port = open_swd(mf, args.connect)
        link, reset, manual = "SWD", port.reset, False
    try:
        timeout = mf.timeout_for(names, benches)
        if tui.available() and not args.plain:
            report = tui.run(port, names, reset, timeout, benches, mf.name, manual_reset=manual)
            print("\n".join(tui.summary(report)))
        else:
            report = monitor(port, reset, timeout, names, benches, follow=args.follow)
    finally:
        port.close()
    _save(report, mf, args, link)
    return exit_code(report)


def cmd_view(args) -> int:
    rec = runs.load(args.run)
    if tui.available() and not args.text:
        tui.view(runs.reopen(rec), title=f"{rec['board']} {rec['date']} (saved)")
    else:
        sys.stdout.write(runs.text(rec))
    return 0


def cmd_compare(args) -> int:
    print("\n".join(runs.compare(runs.load(args.a), runs.load(args.b))))
    return 0


def cmd_parse(args) -> int:
    mf = _manifest(args) if args.board else None
    lines = Path(args.log).read_text(errors="replace").splitlines()
    report = replay(lines, names=mf.names if mf else None)
    if report.started is None:
        print(f"{args.log}: no HWTEST START line", file=sys.stderr)
        return 2
    rec = runs.record(report, mf, link=f"log {args.log}")
    json_path, text_path = runs.save(rec, args.runs)
    print(f"saved {text_path}\n      {json_path}")
    return exit_code(report)


def cmd_sim(args) -> int:
    mf = _manifest(args)
    lines = list(script(mf, fail=args.fail, hang=args.hang, benches=not args.no_bench))
    port = SimPort(lines, speed=args.speed)
    names, benches = mf.select(full=True), ([] if args.no_bench else mf.bench_names)
    if tui.available() and not args.plain:
        report = tui.run(port, names, port.reset, 600.0, benches, mf.name)
    else:
        report = monitor(port, port.reset, 600.0, names, benches)
    if args.save:
        _save(report, mf, args, "sim")
    return exit_code(report)


def cmd_build(args) -> int:
    mf = _manifest(args)
    tests = _chosen(mf, args)
    benches = mf.select_benches(args.bench, args.all_bench)
    board_dir = Path(args.board)
    if board_dir.is_file():
        board_dir = board_dir.parent
    configure = ["cmake", "-S", str(board_dir), "-B", args.build_dir, "-G", "Ninja",
                 f"-DSPARKCORE_TESTS={';'.join(tests)}", f"-DSPARKCORE_BENCHMARKS={';'.join(benches)}", *args.cmake]
    print(" ".join(configure))
    if subprocess.call(configure) != 0:
        return 1
    return subprocess.call(["cmake", "--build", args.build_dir, "-j", str(args.jobs)])


def programmer_command(cli: str, connect: str, binary: str, address: int) -> list[str]:
    """Write + verify the image at the board's flash address, then reset. Never
    option bytes: SparkCore does not touch them (docs/safety.md)."""
    parts = connect.split()
    if any(part.startswith(bad) for part in parts for bad in FORBIDDEN_PROGRAMMER_ARGS):
        raise ValueError("option-byte, read-protection and erase arguments are not allowed (writing verifies itself)")
    return [cli, "-c", *parts, "-w", binary, f"0x{address:08X}", "-v", "-rst"]


def cmd_flash(args) -> int:
    mf = _manifest(args)
    cli = os.environ.get("STM32_PROGRAMMER_CLI") or next(filter(None, map(shutil.which, PROGRAMMER)), None)
    if cli is None:
        print("STM32_Programmer_CLI not found (STM32CubeCLT); or set $STM32_PROGRAMMER_CLI", file=sys.stderr)
        return 2
    if mf.flash_note:
        print(mf.flash_note)
    command = programmer_command(cli, args.connect or "port=SWD mode=UR", args.binary, mf.flash_address)
    print(" ".join(command))
    return subprocess.call(command)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sparkcore.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    def board(sp, required=True):
        sp.add_argument("--board", required=required, help="board directory or its board.json")

    def selection(sp):
        sp.add_argument("tests", nargs="*", help="test names (board.json)")
        sp.add_argument("--all", action="store_true", help="every test that needs no wiring")
        sp.add_argument("--full", action="store_true", help="every test")
        sp.add_argument("--select", action="append", default=[], metavar="NAME",
                        help="a named test set of the board (board.json selections, e.g. all-sdmmc); repeatable")
        sp.add_argument("--bench", nargs="*", default=[], help="benchmarks (run only when every test passed)")
        sp.add_argument("--all-bench", action="store_true", help="every benchmark of the board")

    r = sub.add_parser("run", help="reset the board and show its report; saves the run")
    board(r)
    selection(r)
    r.add_argument("--without", nargs="*", default=[], help="leave these tests out of --all/--full")
    r.add_argument("--uart", help="serial port instead of SWD")
    r.add_argument("--connect", default="", help="probe selection, e.g. sn=0670FF...")
    r.add_argument("--plain", action="store_true", help="no terminal UI")
    r.add_argument("--follow", action="store_true", help="plain: keep echoing live values")
    r.add_argument("--runs", default="runs", help="where runs are saved (default: runs/)")
    r.set_defaults(func=cmd_run)

    v = sub.add_parser("view", help="reopen a saved run")
    v.add_argument("run")
    v.add_argument("--text", action="store_true", help="print the text version")
    v.set_defaults(func=cmd_view)

    c = sub.add_parser("compare", help="what changed between two saved runs")
    c.add_argument("a")
    c.add_argument("b")
    c.set_defaults(func=cmd_compare)

    pa = sub.add_parser("parse", help="save a captured log as a run")
    board(pa, required=False)
    pa.add_argument("log")
    pa.add_argument("--runs", default="runs")
    pa.set_defaults(func=cmd_parse)

    s = sub.add_parser("sim", help="a scripted run without a board")
    board(s)
    s.add_argument("--fail", help="this test fails")
    s.add_argument("--hang", help="this test hangs")
    s.add_argument("--no-bench", action="store_true")
    s.add_argument("--speed", type=float, default=1.0)
    s.add_argument("--plain", action="store_true")
    s.add_argument("--save", action="store_true")
    s.add_argument("--runs", default="runs")
    s.set_defaults(func=cmd_sim)

    b = sub.add_parser("build", help="configure and build a board's test image")
    board(b)
    selection(b)
    b.add_argument("-B", "--build-dir", required=True)
    b.add_argument("-j", "--jobs", type=int, default=2)
    b.add_argument("cmake", nargs=argparse.REMAINDER, help="after --: more cmake arguments (toolchain, board root)")
    b.set_defaults(func=cmd_build)

    f = sub.add_parser("flash", help="write a test image (never option bytes)")
    board(f)
    f.add_argument("binary")
    f.add_argument("--connect", default="", help="STM32_Programmer_CLI connect string")
    f.set_defaults(func=cmd_flash)
    return p


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if getattr(args, "cmake", None) and args.cmake[:1] == ["--"]:
        args.cmake = args.cmake[1:]
    try:
        return args.func(args)
    except (ValueError, OSError) as error:
        print(f"sparkcore: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

"""Plain monitor (no terminal UI): resets the board, echoes its report and
returns the parsed run. For CI, pipes and terminals curses cannot drive."""

from __future__ import annotations

import time
from typing import Callable, Optional

from .protocol import START_RE, Report

EXIT_CODES = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 3}  # 2: usage, 4: no verdict


def monitor(port, reset: Callable[[], None], timeout: float, names: Optional[list[str]] = None,
            benches: Optional[list[str]] = None, follow: bool = False, echo: Callable[[str], None] = print,
            clock: Callable[[], float] = time.monotonic) -> Report:
    """Only lines after the start banner count: the previous image repeats its
    own result until the reset. With follow, keeps echoing (live values) until
    the timeout after the verdict."""
    report = Report(names or [], clock(), benches)
    reset()
    started, buffer = False, b""
    deadline = clock() + timeout
    while clock() < deadline:
        buffer += port.read(256)
        *lines, buffer = buffer.split(b"\n")
        for raw in lines:
            line = raw.decode("ascii", "replace").rstrip("\r")
            if START_RE.search(line):
                started = True
            if not started:
                continue
            echo(line)
            report.feed(line, clock())
            if report.verdict and not follow:
                return report
    return report


def exit_code(report: Report) -> int:
    return EXIT_CODES.get(report.verdict or "", 4)

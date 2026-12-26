"""A scripted run without a board: lines in the firmware's format for any
manifest, fed to the live view or the monitor at a readable pace (sparkcore.py
sim). Also used by the tests."""

from __future__ import annotations

import time
from typing import Iterator, Optional

from . import __version__
from .manifest import Manifest


def script(manifest: Manifest, fail: Optional[str] = None, hang: Optional[str] = None,
           benches: bool = True) -> Iterator[tuple[float, str]]:
    """(delay before the line, line). fail/hang: a test that fails or hangs."""
    names = manifest.select(full=True)
    bench_names = manifest.bench_names if benches else []
    yield 0.2, f"HWTEST START: {manifest.name} hardware test, {len(names)} test(s): {' '.join(names)}"
    yield 0.0, f"HWTEST BOARD: board={manifest.name}; firmware=sim; sparkcore={__version__}; benchmarks={len(bench_names)}"
    results = {}
    for name in names:
        test = manifest.test(name)
        yield 0.1, ""
        yield 0.0, f"[{name}] {test.what}"
        bus = manifest.bus_for(name)
        if bus:
            yield 0.3, f"  ..    sweeping {bus.what} to {bus.max} {bus.unit}"
            yield 0.4, f"  ok    {bus.what}: all steps up to {bus.max} {bus.unit}"
        yield 0.3, f"  ..    checking {name}"
        if name == hang:
            yield 1.5, ""
            yield 0.0, f"HWTEST RESUME: test '{name}' hung and the watchdog reset the board"
            yield 0.0, "  --    the steps after it were not run"
            results[name] = "FAIL"
            continue
        ok = name != fail
        yield 0.3, f"  {'ok  ' if ok else 'FAIL'}  {name} {'works' if ok else 'does not answer'}"
        yield 0.0, f"  val   {name} time = 1.250 ms"
        results[name] = "PASS" if ok else "FAIL"
        yield 0.0, f"[{name}] {results[name]} (1200 ms)"
    if bench_names:
        blocker = next((n for n in names if results[n] != "PASS"), None)
        if blocker:
            yield 0.1, f"HWTEST BENCH SKIPPED: test '{blocker}' failed; benchmarks run only when every test passed"
        else:
            yield 0.1, f"HWTEST BENCH START: {len(bench_names)} benchmark(s): {' '.join(bench_names)}"
            for name in bench_names:
                yield 0.1, f"[bench {name}] {name} benchmark"
                yield 0.4, f"  bench {name} score = 123.456 units/s"
                yield 0.0, f"[bench {name}] DONE (2000 ms)"
            yield 0.0, "HWTEST BENCH END"
    yield 0.1, ""
    for name in names:
        bus = manifest.bus_for(name)
        extra = f", passed up to {bus.max / 1000:.3f} MHz" if bus and bus.unit == "kHz" and results[name] == "PASS" else ""
        yield 0.0, f"  {name:<8} {results[name]}{extra}"
    verdict = "FAIL" if "FAIL" in results.values() else "PASS"
    passed = sum(r == "PASS" for r in results.values())
    yield 0.0, f"HWTEST RESULT: {verdict} ({passed} passed, {len(names) - passed} failed, 0 skipped)"
    yield 0.0, "Press r to run again."


class SimPort:
    """Looks like a link to the live view and the monitor."""
    port = "sim"
    in_waiting = 256
    silence_help = "simulated board"

    def __init__(self, lines: list[tuple[float, str]], speed: float = 1.0, clock=time.monotonic):
        self.lines, self.speed, self.clock = lines, speed, clock
        self.at, self.next_time = 0, None

    def reset(self) -> None:
        self.at, self.next_time = 0, self.clock()

    def read(self, size: int = 1) -> bytes:
        if self.next_time is None:
            return b""
        out = b""
        while self.at < len(self.lines) and self.clock() >= self.next_time:
            delay, line = self.lines[self.at]
            out += (line + "\r\n").encode()
            self.at += 1
            if self.at < len(self.lines):
                self.next_time += self.lines[self.at][0] / max(self.speed, 1e-6)
        if not out:
            time.sleep(0.005)
        return out

    def write(self, data: bytes) -> int:
        if b"r" in data:
            self.reset()
        return len(data)

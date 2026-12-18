"""The result protocol (docs/protocol.md): the lines the firmware prints, turned
into the state of one run. The same parser serves the live view, the plain
monitor, saved runs (which keep the raw lines) and the simulator."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Union

NAME = r"[\w-]+"
START_RE = re.compile(r"HWTEST START: (.*?) hardware test, \d+ test\(s\):((?: " + NAME + r")*)")
BOARD_RE = re.compile(r"HWTEST BOARD: (.*)")
RESUME_RE = re.compile(r"HWTEST RESUME: test '(" + NAME + r")' hung")
RESULT_RE = re.compile(r"HWTEST RESULT: (PASS|FAIL|INCOMPLETE)\b")
BENCH_START_RE = re.compile(r"HWTEST BENCH START: \d+ benchmark\(s\):((?: " + NAME + r")*)")
BENCH_SKIPPED_RE = re.compile(r"HWTEST BENCH SKIPPED: test '(" + NAME + r")' ([^;]+);")
BENCH_HUNG_RE = re.compile(r"HWTEST BENCH HUNG: benchmark '(" + NAME + r")' hung")
BENCH_END = "HWTEST BENCH END"
HEAD_RE = re.compile(r"\[(bench )?(" + NAME + r")\] (.*)")
END_RE = re.compile(r"(PASS|FAIL|SKIP|DONE) \((\d+) ms\)$")
SUMMARY_RE = re.compile(r"  (" + NAME + r") +(PASS|FAIL|SKIP|NOT RUN)( \([^)]*\))?(?:, passed up to (.+))?$")
VALUE_RE = re.compile(r"(.+?) = (-?\d+(?:\.\d+)?) ?(.*)$")
LIVE_RE = re.compile(r"([A-Za-z][\w-]{0,15}): ")
WORDS_RE = re.compile(r"(\d+) good, (\d+) bad words")
MHZ_RE = re.compile(r"(\d+(?:\.\d+)?) MHz")
STEPS = {"  ok    ": "ok", "  FAIL  ": "fail", "  skip  ": "skip", "  warn  ": "warn", "  ..    ": "doing",
         "  --    ": "info", "  val   ": "value", "  bench ": "metric"}
STATES = ("PASS", "FAIL", "SKIP", "DONE")


@dataclass
class Step:
    kind: str  # ok | fail | skip | warn | doing | info | limit | value | metric
    text: str
    start: float
    seconds: Optional[float] = None  # of a "doing" step, once something followed it
    stalled: bool = False            # the board hung during it


@dataclass
class Value:
    name: str
    number: float
    unit: str


@dataclass
class Item:
    """A test or a benchmark."""
    name: str
    what: str = ""
    state: str = "waiting"  # waiting | running | PASS | FAIL | SKIP | DONE (benchmarks)
    steps: list[Step] = field(default_factory=list)
    start: float = 0.0
    seconds: Optional[float] = None
    top_clock: str = ""  # "passed up to ..." of a test
    hung: bool = False
    good: int = 0  # memory words that read back right and wrong, all steps together
    bad: int = 0
    values: list[Value] = field(default_factory=list)  # val lines (tests) or bench lines (benchmarks)
    bench: bool = False

    @property
    def done(self) -> bool:
        return self.state in STATES

    def add(self, kind: str, text: str, now: float) -> None:
        self.settle(now)
        words = WORDS_RE.search(text)
        if words:
            self.good += int(words.group(1))
            self.bad += int(words.group(2))
        if kind in ("value", "metric"):
            match = VALUE_RE.match(text)
            if match:
                self.values.append(Value(match.group(1).strip(), float(match.group(2)), match.group(3).strip()))
        self.steps.append(Step(kind, text, now))

    def settle(self, now: float) -> None:
        if self.steps and self.steps[-1].kind == "doing" and self.steps[-1].seconds is None:
            self.steps[-1].seconds = now - self.steps[-1].start

    def finish(self, state: str, now: float, seconds: Optional[float] = None) -> None:
        self.settle(now)
        self.state = state
        self.seconds = now - self.start if seconds is None else seconds


Test = Item  # the old name


class Report:
    """State of one run, from the lines the board prints."""

    def __init__(self, names: list[str], now: float, benches: Optional[list[str]] = None, board: str = ""):
        self.tests = [Item(name) for name in names]
        self.benches = [Item(name, bench=True) for name in (benches or [])]
        self.board = board
        self.firmware = ""
        self.sparkcore = ""
        self.begun = now  # this attempt, for the time without an answer
        self.started: Optional[float] = None
        self.ended: Optional[float] = None
        self.current: Optional[Item] = None
        self.verdict: Optional[str] = None
        self.bench_skipped = ""  # why the benchmarks did not run
        self.bench_section = False
        self.warning = ""
        self.live: dict[str, str] = {}
        self.log: list[str] = []
        self.times: list[float] = []  # when each log line came

    # ---- queries
    def find(self, name: str) -> Optional[Item]:
        return next((test for test in self.tests if test.name == name), None)

    def find_bench(self, name: str) -> Optional[Item]:
        return next((bench for bench in self.benches if bench.name == name), None)

    def count(self, state: str) -> int:
        return sum(test.state == state for test in self.tests)

    @property
    def items(self) -> list[Item]:
        return self.tests + self.benches

    # ---- input
    def feed(self, line: str, now: float) -> None:
        begin = START_RE.search(line)
        if begin:
            keep = self.begun
            benches = [bench.name for bench in self.benches]
            self.__init__(begin.group(2).split(), keep, benches, begin.group(1))
            self.started = now
        elif self.started is None:
            return  # still the previous image
        if self.verdict is None:  # then only live values and the result, again and again
            self.log.append(line)
            self.times.append(now)
        if begin:
            return

        board = BOARD_RE.match(line)
        if board:
            fields = dict(part.strip().partition("=")[::2] for part in board.group(1).split(";") if "=" in part)
            self.board = fields.get("board", self.board)
            self.firmware = fields.get("firmware", "")
            self.sparkcore = fields.get("sparkcore", "")
            count = int(fields.get("benchmarks", "0") or 0)
            if count == 0:
                self.benches = []
            return
        bench_start = BENCH_START_RE.search(line)
        if bench_start:
            self.benches = [Item(name, bench=True) for name in bench_start.group(1).split()]
            self.bench_section = True
            return
        skipped = BENCH_SKIPPED_RE.search(line)
        if skipped:
            self.bench_skipped = f"test '{skipped.group(1)}' {skipped.group(2)}"
            for bench in self.benches:
                bench.state = "SKIP"
            return
        hung = BENCH_HUNG_RE.search(line)
        if hung:
            self.bench_section = True
            bench = self.find_bench(hung.group(1))
            if bench:
                self._hung(bench, now)
            return
        if line.startswith(BENCH_END):
            self.bench_section, self.current = False, None
            return

        resume, result, head = RESUME_RE.search(line), RESULT_RE.search(line), HEAD_RE.match(line)
        if resume:
            test = self.find(resume.group(1))
            if test:
                self._hung(test, now)
        elif result:
            if self.verdict is None:
                self.verdict, self.ended, self.current = result.group(1), now, None
        elif head and (self.find_bench(head.group(2)) if head.group(1) else self.find(head.group(2))):
            item = self.find_bench(head.group(2)) if head.group(1) else self.find(head.group(2))
            end = END_RE.match(head.group(3))
            if end:
                item.finish(end.group(1), now, int(end.group(2)) / 1000)
                self.current = None
            else:
                item.what, item.state, item.start, item.steps = head.group(3), "running", now, []
                item.good = item.bad = 0
                item.values = []
                self.current = item
        elif line[:8] in STEPS and self.current:
            self.step(self.current, STEPS[line[:8]], line[8:].strip(), now)
        elif line.startswith("WARNING:"):
            self.warning = line
        elif LIVE_RE.match(line) and not line.startswith("HWTEST"):
            self.live[line.split(":")[0]] = line
        else:
            end = SUMMARY_RE.match(line)
            test = self.find(end.group(1)) if end else None
            if test and end.group(2) != "NOT RUN":  # the firmware has the last word
                test.state, test.top_clock = end.group(2), end.group(4) or ""

    def _hung(self, item: Item, now: float) -> None:
        if item.steps and item.steps[-1].kind == "doing":
            item.steps[-1].stalled = True
        item.hung = True
        item.finish("FAIL", now)
        item.add("fail", f"the {'benchmark' if item.bench else 'test'} hung here and the watchdog reset the board", now)
        self.current = item  # its explanation follows

    def step(self, item: Item, kind: str, text: str, now: float) -> None:
        if text.startswith("LIMIT: "):
            kind, text = "limit", text[len("LIMIT: "):]
        elif item.hung and "this is its limit" in text:
            # Above the firmware's clock a stall only marks the limit.
            for step in item.steps:
                if step.kind == "fail" and "hung here" in step.text:
                    step.kind = "limit"
            item.state = "SKIP" if any(s.kind == "skip" for s in item.steps) else "PASS"
            kind = "limit"
        item.add(kind, text, now)


def replay(lines: list[str], times: Optional[list[float]] = None, names: Optional[list[str]] = None) -> Report:
    """A report from saved lines (a run file or a captured log)."""
    report = Report(names or [], 0.0)
    for i, line in enumerate(lines):
        report.feed(line, times[i] if times and i < len(times) else float(i) * 0.001)
    return report


def warnings(item: Item) -> list[str]:
    return [step.text for step in item.steps if step.kind == "warn"]


def limits(item: Item) -> list[str]:
    return [step.text for step in item.steps if step.kind == "limit"]


def top_khz(text: str) -> Optional[int]:
    """"166.250 MHz" -> 166250."""
    match = MHZ_RE.search(text or "")
    return round(float(match.group(1)) * 1000) if match else None


Line = Union[str, bytes]

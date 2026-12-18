"""Live view of a run: the tests (and benchmarks) that are done, the one that
runs with every step, the ones to come, what the board sent, and the overall
result. Plain curses, no extra packages.

Three panes, each with its own scrolling: the list (left), the details of the
shown test (right, top) and the raw output (right, bottom). Tab moves the
focus; the arrow keys, PgUp/PgDn, Home/End and the mouse wheel (over a pane)
scroll. A pane that was scrolled stays where it is while lines stream in; End
(or scrolling back to the bottom) makes it follow again.

`frame()` turns a Report into styled rows (tested without a terminal), `run()`
is the terminal and the link, `view()` shows a saved run."""

from __future__ import annotations

import locale
import os
import sys
import textwrap
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .protocol import Item, Report

SILENCE_S = 6.0  # nothing received for this long: say what to check
STUCK_S = 30.0  # the watchdog resets a hung board well before this
LIVE_LINES = 3

UTF8 = {"ok": "✓", "fail": "✗", "skip": "–", "warn": "!", "doing": "·", "info": " ", "limit": "▲", "waiting": "○",
        "value": "=", "metric": "»", "spin": "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", "full": "█", "empty": "░", "rule": "─", "bar": "│",
        "up": "↑↓"}
ASCII = {"ok": "+", "fail": "X", "skip": "-", "warn": "!", "doing": ".", "info": " ", "limit": "^", "waiting": "o",
         "value": "=", "metric": ">", "spin": "|/-\\", "full": "#", "empty": ".", "rule": "-", "bar": "|",
         "up": "up/down"}
STATE_KIND = {"PASS": "ok", "FAIL": "fail", "SKIP": "skip", "DONE": "ok"}
STEP_STYLE = {"ok": "text", "fail": "fail", "skip": "skip", "warn": "skip", "doing": "dim", "info": "dim",
              "limit": "limit", "value": "live", "metric": "live"}
LIST_WIDTH = 30
MIN_SIZE = (64, 18)
PANES = ("list", "detail", "output")

Segment = tuple[str, str]  # text, style
Row = list[Segment]


@dataclass
class Scroll:
    """top: first line shown, or None to follow the end (list: the shown item)."""
    top: Optional[int] = None
    height: int = 1  # set by frame()
    count: int = 0   # set by frame()

    def start(self) -> int:
        end = max(self.count - self.height, 0)
        return end if self.top is None else min(max(self.top, 0), end)

    def by(self, delta: int) -> None:
        end = max(self.count - self.height, 0)
        top = min(max(self.start() + delta, 0), end)
        self.top = None if top >= end and delta > 0 else top

    def home(self) -> None:
        self.top = 0

    def end(self) -> None:
        self.top = None


@dataclass
class View:
    selected: Optional[str] = None  # "test:name" / "bench:name"; None: follow the running one
    focus: str = "list"
    scroll: dict = field(default_factory=lambda: {name: Scroll() for name in PANES})
    big_output: bool = False        # the output pane takes the whole right side
    shown: str = ""                 # set by frame(): key of the item on the right
    order: list = field(default_factory=list)  # set by frame(): list keys in display order
    areas: dict = field(default_factory=dict)  # set by frame(): pane -> (top, bottom, left, right)
    title: str = ""


def key_of(item: Item) -> str:
    return ("bench:" if item.bench else "test:") + item.name


def fit(row: Row, width: int) -> Row:
    """Exactly `width` characters."""
    out, left = [], width
    for text, style in row:
        if len(text) > left:
            text = text[:left]
        if text:
            out.append((text, style))
        left -= len(text)
    if left:
        out.append((" " * left, "text"))
    return out


def spread(left: Row, right: Row, width: int) -> Row:
    room = width - sum(len(text) for text, _ in right)
    return fit(left, max(room, 0)) + fit(right, min(width, width - room))


def seconds(value: float) -> str:
    return f"{value:.1f} s" if value < 60 else f"{int(value) // 60}:{int(value) % 60:02d}"


def spinner(glyphs: dict, now: float) -> str:
    return glyphs["spin"][int(now * 8) % len(glyphs["spin"])]


def item_row(item: Item, shown: str, glyphs: dict, now: float) -> Row:
    mark = ">" if key_of(item) == shown else " "
    kind = STATE_KIND.get(item.state)
    if kind:
        icon, style, name_style = glyphs[kind], kind, "text"
        right = seconds(item.seconds or 0.0)
        note = {"FAIL": "hung" if item.hung else "FAIL", "SKIP": "skipped"}.get(item.state, "") or item.top_clock
    elif item.state == "running":
        icon, style, name_style = spinner(glyphs, now), "doing", "title"
        right, note = seconds(now - item.start), ""
    else:
        icon, style, name_style, right, note = glyphs["waiting"], "dim", "dim", "", ""
    selected = "select" if mark == ">" else None
    return spread([(mark, "doing"), (icon + " ", style), (f"{item.name:<8}", selected or name_style), (f" {note}", style)],
                  [(right, "dim")], LIST_WIDTH - 1)


def list_rows(report: Report, view: View, glyphs: dict, now: float) -> tuple[list[Row], int, list[str]]:
    """Done, running and coming tests, then the benchmarks; the row of the shown
    one; the keys in display order."""
    rows, at, order = [], 0, []
    groups = (("DONE", [t for t in report.tests if t.done]), ("NOW", [t for t in report.tests if t.state == "running"]),
              ("TO COME", [t for t in report.tests if t.state == "waiting"]), ("BENCHMARKS", report.benches))
    for label, items in groups:
        if not items:
            continue
        rows.append([(f" {label}", "label")])
        if label == "BENCHMARKS" and report.bench_skipped:
            rows += [[("  " + part, "skip")] for part in textwrap.wrap("skipped: " + report.bench_skipped, LIST_WIDTH - 3)]
        for item in items:
            if key_of(item) == view.shown:
                at = len(rows)
            order.append(key_of(item))
            rows.append(item_row(item, view.shown, glyphs, now))
    return rows, at, order


def step_rows(item: Item, width: int, glyphs: dict, now: float) -> list[Row]:
    rows = []
    for step in item.steps:
        active = step.kind == "doing" and step.seconds is None and item.state == "running"
        icon, style, time_text = glyphs[step.kind], STEP_STYLE[step.kind], ""
        if active:
            icon, style, time_text = spinner(glyphs, now), "doing", seconds(now - step.start)
        elif step.stalled:
            icon, style = glyphs["fail"], "limit" if item.state != "FAIL" else "fail"
        elif step.kind == "doing" and (step.seconds or 0.0) >= 0.1:
            time_text = seconds(step.seconds)
        icon_style = style if step.kind != "ok" else "ok"
        room = max(width - 3 - 8, 10)
        for n, part in enumerate(textwrap.wrap(step.text, room) or [""]):
            left = [(f"{icon if n == 0 else ' '}  ", icon_style), (part, style)]
            rows.append(spread(left, [(time_text if n == 0 else "", "dim")], width))
    return rows


def words_row(item: Item) -> Row:
    """Memory reads of the whole test so far, good and bad."""
    total = item.good + item.bad
    if not total:
        return []
    share = 100 * item.good / total
    percent = "100%" if not item.bad else f"{min(share, 99.9999):.4f}%"
    return [("reads  ", "dim"), (f"{item.good:,} good", "ok"), ("   ", "dim"),
            (f"{item.bad:,} bad", "fail" if item.bad else "dim"), (f"   {percent} good", "dim")]


def headline(report: Report, glyphs: dict, now: float, notice: str) -> Row:
    """What happens now, or how it ended."""
    if report.verdict:
        names = {s: ", ".join(t.name for t in report.tests if t.state == s) for s in ("FAIL", "SKIP")}
        text = {"PASS": f"every test passed ({report.count('PASS')})",
                "FAIL": f"failed: {names['FAIL']}" + (f"; skipped: {names['SKIP']}" if names["SKIP"] else ""),
                "INCOMPLETE": f"nothing failed, but skipped: {names['SKIP']}"}[report.verdict]
        if report.benches:
            done = sum(b.state == "DONE" for b in report.benches)
            text += (f"; benchmarks skipped ({report.bench_skipped})" if report.bench_skipped else
                     f"; benchmarks {done}/{len(report.benches)} done")
        style = {"PASS": "ok", "FAIL": "fail", "INCOMPLETE": "skip"}[report.verdict]
        return [(f" {report.verdict} ", style + "_box"), (f"  {text}", style)]
    if notice:
        return [(f" {notice}", "skip")]
    if report.started is None:
        return [(f" {spinner(glyphs, now)} waiting for the board's first message", "doing")]
    item = report.current
    if not item or item.state != "running":
        return [(f" {spinner(glyphs, now)} starting the next {'benchmark' if report.bench_section else 'test'}", "doing")]
    last = item.steps[-1] if item.steps else None
    text = last.text if last and last.kind == "doing" else item.what
    return [(f" {spinner(glyphs, now)} {'bench ' if item.bench else ''}{item.name}: {text}", "doing")]


def pick(report: Report, view: View) -> Item:
    if view.selected:
        kind, _, name = view.selected.partition(":")
        found = report.find_bench(name) if kind == "bench" else report.find(name)
        if found:
            return found
    if report.current:
        return report.current
    if report.verdict:
        failed = next((t for t in report.items if t.state == "FAIL"), None)
        if failed:
            return failed
    done = [t for t in report.items if t.done]
    return done[-1] if done else report.tests[0] if report.tests else Item("none")


def frame(report: Report, view: View, width: int, height: int, now: float, glyphs: dict = UTF8,
          notice: str = "", port: str = "") -> list[Row]:
    if width < MIN_SIZE[0] or height < MIN_SIZE[1]:
        rows = [headline(report, glyphs, now, notice), [(f" Make the window at least {MIN_SIZE[0]} x {MIN_SIZE[1]}", "dim")]]
        return [fit(row, width) for row in (rows + [[]] * height)[:height]]

    # ---- top: overall result
    total, done = len(report.tests), sum(t.done for t in report.tests)
    elapsed = (report.ended or now) - (report.started if report.started is not None else now)
    name = view.title or (f"{report.board} hardware test" if report.board else "SparkCore hardware test")
    top = [spread([(f" {name}", "title")], [(f"{report.firmware}  {port}  {seconds(elapsed)} ", "dim")], width)]
    bar = max(width - 48, 10)
    full = bar * done // max(total, 1)
    top.append(fit([(" ", "text"), (glyphs["full"] * full, "fail" if report.count("FAIL") else "ok"),
                    (glyphs["empty"] * (bar - full), "dim"), (f"  {done}/{total}", "title"),
                    (f"   {report.count('PASS')} passed", "ok"),
                    (f"  {report.count('FAIL')} failed", "fail" if report.count("FAIL") else "dim"),
                    (f"  {report.count('SKIP')} skipped", "skip" if report.count("SKIP") else "dim")], width))
    top.append(fit(headline(report, glyphs, now, notice), width))
    top.append([(glyphs["rule"] * width, "dim")])

    # ---- bottom: live values, keys
    bottom = [[(glyphs["rule"] * width, "dim")]]
    if report.warning:
        bottom += [fit([(f" {part}", "skip")], width) for part in textwrap.wrap(report.warning, width - 2)[:2]]
    bottom += [fit([(f" {text}", "live")], width) for text in list(report.live.values())[-LIVE_LINES:]]
    keys = f" tab pane ({view.focus})   {glyphs['up']} pgup/pgdn home/end scroll   f follow   o output"
    bottom.append(fit([(keys + ("   r run again" if report.verdict else "") + "   q quit", "dim")], width))

    room = height - len(top) - len(bottom)
    shown = pick(report, view)
    if key_of(shown) != view.shown:
        view.scroll["detail"] = Scroll()  # another item: start at its end
    view.shown = key_of(shown)
    right_width = width - LIST_WIDTH - 2

    # ---- left: the list
    left, at, view.order = list_rows(report, view, glyphs, now)
    ls = view.scroll["list"]
    ls.height, ls.count = room, len(left)
    if ls.top is None:  # follow the shown item
        first = min(max(at - room + 2, 0), max(len(left) - room, 0))
    else:
        first = ls.start()
    left = left[first:first + room]

    # ---- right: details over output
    out_height = room if view.big_output else max(room // 3, 4)
    det_height = room - out_height - 1 if not view.big_output else 0
    right: list[Row] = []
    y0 = len(top)
    if det_height > 0:
        style = {"PASS": "ok", "FAIL": "fail", "SKIP": "skip", "DONE": "ok", "running": "doing"}.get(shown.state, "dim")
        state = {"running": "running", "waiting": "to come"}.get(shown.state, shown.state)
        title = [(("bench " if shown.bench else "") + f"{shown.name}  ", "title" if view.focus != "detail" else "select"),
                 (f"{state}  ", style), (shown.what, "dim")]
        detail = step_rows(shown, right_width, glyphs, now) or [[("Not started yet.", "dim")]]
        words = words_row(shown)
        head = [title] + ([words] if words else [])
        ds = view.scroll["detail"]
        ds.height, ds.count = max(det_height - len(head), 1), len(detail)
        start = ds.start()
        if ds.top is not None and start < max(ds.count - ds.height, 0):
            head[0] = head[0] + [(f"   {max(ds.count - ds.height - start, 0)} more below", "dim")]
        right += head + detail[start:start + ds.height]
        right += [[]] * (det_height - len(right))
        view.areas["detail"] = (y0, y0 + det_height, LIST_WIDTH + 2, width)
    out_title: Row = [("What the board sent", "title" if view.focus != "output" else "select")]
    lines = [fit([(part, "fail" if line.startswith("  FAIL") else "text")], right_width)
             for line in report.log for part in (textwrap.wrap(line, right_width, drop_whitespace=False) or [""])]
    os_ = view.scroll["output"]
    os_.height, os_.count = max(out_height - 1, 1), len(lines)
    start = os_.start()
    if os_.top is not None and start < max(os_.count - os_.height, 0):
        out_title = out_title + [(f"   {os_.count - os_.height - start} lines below", "dim")]
    if det_height > 0:
        right.append([(glyphs["rule"] * right_width, "dim")])
    right += [out_title] + lines[start:start + os_.height]
    view.areas["output"] = (y0 + room - out_height, y0 + room, LIST_WIDTH + 2, width)
    view.areas["list"] = (y0, y0 + room, 0, LIST_WIDTH)

    middle = []
    for i in range(room):
        middle.append(fit(left[i] if i < len(left) else [], LIST_WIDTH) + [(glyphs["bar"] + " ", "dim")] +
                      fit(right[i] if i < len(right) else [], right_width))
    return top + middle + bottom


def summary(report: Report) -> list[str]:
    """For the scrollback, after the window closed."""
    lines = []
    for test in report.tests:
        state = test.state if test.done else "NOT RUN"
        extra = f", passed up to {test.top_clock}" if test.top_clock else ""
        lines.append(f"  {test.name:<8} {state}{' (hung)' if test.hung and state == 'FAIL' else ''}{extra}")
        if test.good + test.bad:
            lines.append(f"             reads: {test.good:,} good, {test.bad:,} bad")
        lines += [f"             warning: {step.text}" for step in test.steps if step.kind == "warn"]
        if state != "PASS":
            lines += [f"             {step.text}" for step in test.steps if step.kind in ("fail", "skip")]
    if report.bench_skipped:
        lines.append(f"  benchmarks skipped: {report.bench_skipped}")
    for bench in report.benches:
        state = bench.state if bench.done else "NOT RUN"
        lines.append(f"  bench {bench.name:<8} {state}{' (hung)' if bench.hung else ''}")
        lines += [f"             {v.name} = {v.number:g} {v.unit}".rstrip() for v in bench.values]
    return lines


# ------------------------------------------------------------------ input

WHEEL_UP = 0x80000       # BUTTON4_PRESSED
WHEEL_DOWN = 0x8000000   # BUTTON5_PRESSED (ncurses 6 ABI)


def press(curses, key: int, report: Report, view: View, mouse: Optional[tuple[int, int, int]] = None) -> None:
    """One key (or mouse event: (x, y, bstate) with key == curses.KEY_MOUSE)."""
    if key == getattr(curses, "KEY_MOUSE", -2) and mouse:
        x, y, state = mouse
        pane = next((name for name, (t, b, l, r) in view.areas.items() if t <= y < b and l <= x < r), None)
        if pane is None:
            return
        up = state & getattr(curses, "BUTTON4_PRESSED", WHEEL_UP)
        down = state & getattr(curses, "BUTTON5_PRESSED", WHEEL_DOWN)
        if up or down:
            view.scroll[pane].by(-3 if up else 3)
        elif state:
            view.focus = pane
        return
    if key in (9, getattr(curses, "KEY_BTAB", -3)):  # tab, shift-tab
        panes = [p for p in PANES if p != "detail" or not view.big_output]
        at = panes.index(view.focus) if view.focus in panes else 0
        view.focus = panes[(at + (1 if key == 9 else -1)) % len(panes)]
        return
    s = view.scroll[view.focus]
    page = max(s.height - 1, 1)
    if key in (curses.KEY_UP, ord("k"), curses.KEY_DOWN, ord("j")):
        step = -1 if key in (curses.KEY_UP, ord("k")) else 1
        if view.focus == "list":
            order = view.order or [view.shown]
            at = order.index(view.shown) if view.shown in order else 0
            view.selected = order[min(max(at + step, 0), len(order) - 1)]
            s.top = None  # keep the selection in view
        else:
            s.by(step)
    elif key in (curses.KEY_PPAGE, ord("b")):
        s.by(-page)
    elif key in (curses.KEY_NPAGE, ord(" ")):
        s.by(page)
    elif key in (curses.KEY_HOME, ord("g")):
        s.home()
    elif key in (curses.KEY_END, ord("G")):
        s.end()
    elif key in (ord("f"), ord("F")):
        view.selected = None
        for pane in PANES:
            view.scroll[pane].end()
    elif key in (ord("o"), ord("O")):
        view.big_output = not view.big_output
        if view.big_output and view.focus == "detail":
            view.focus = "output"


def make_styles(curses) -> dict[str, int]:
    colours = {"ok": curses.COLOR_GREEN, "fail": curses.COLOR_RED, "skip": curses.COLOR_YELLOW,
               "limit": curses.COLOR_MAGENTA, "doing": curses.COLOR_CYAN, "live": curses.COLOR_BLUE}
    styles = {"text": curses.A_NORMAL, "dim": curses.A_DIM, "title": curses.A_BOLD,
              "label": curses.A_DIM | curses.A_BOLD, "select": curses.A_REVERSE}
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        for number, (name, colour) in enumerate(colours.items(), 1):
            curses.init_pair(number, colour, -1)
            styles[name] = curses.color_pair(number)
    for name in colours:
        styles.setdefault(name, curses.A_NORMAL)
    styles["fail"] |= curses.A_BOLD
    styles["doing"] |= curses.A_BOLD
    for name in ("ok", "fail", "skip"):
        styles[name + "_box"] = styles[name] | curses.A_REVERSE | curses.A_BOLD
    return styles


# ------------------------------------------------------------------ terminal

def available() -> bool:
    """A real terminal that curses can drive (not a pipe or CI)."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()) or os.environ.get("TERM", "dumb") == "dumb":
        return False
    try:
        import curses
        curses.setupterm()
    except Exception:  # no curses, or no terminfo entry
        return False
    return True


def _screen_loop(curses, screen, draw_rows: Callable[[int, int], list[Row]], tick: Callable[[], bool],
                 on_key: Callable[[int, Optional[tuple]], bool]) -> None:
    curses.curs_set(0)
    screen.nodelay(True)
    screen.keypad(True)
    curses.mousemask(curses.ALL_MOUSE_EVENTS | getattr(curses, "REPORT_MOUSE_POSITION", 0))
    curses.mouseinterval(0)
    styles = make_styles(curses)
    while True:
        if not tick():
            return
        key = screen.getch()
        while key != -1:
            mouse = None
            if key == curses.KEY_MOUSE:
                try:
                    _, x, y, _, state = curses.getmouse()
                    mouse = (x, y, state)
                except curses.error:
                    mouse = None
            if not on_key(key, mouse):
                return
            key = screen.getch()
        height, width = screen.getmaxyx()
        rows = draw_rows(width, height)
        screen.erase()
        for y, row in enumerate(rows):
            x = 0
            for text, style in row:
                try:
                    screen.addstr(y, x, text, styles.get(style, 0))
                except curses.error:
                    pass  # the last cell of the window
                x += len(text)
        screen.refresh()
        time.sleep(0.02)


def run(port, names: list[str], reset: Callable[[], None], timeout: float, benches: Optional[list[str]] = None,
        board: str = "", manual_reset: bool = False, clock: Callable[[], float] = time.monotonic) -> Report:
    """Resets the board and shows its report until the user quits. `port` is an
    open SwdLink or pyserial port with a short read timeout. The verdict is None
    when the user quit early or the board never finished."""
    import curses

    state = {"report": Report(names, clock(), benches, board), "view": View(), "buffer": b"", "heard": clock(),
             "notice": "", "reset": False}
    utf8 = "utf" in locale.getpreferredencoding(False).lower()

    def tick() -> bool:
        report = state["report"]
        if not state["reset"]:
            state["reset"] = True
            reset()
        state["buffer"] += port.read(max(1, min(getattr(port, "in_waiting", 256) or 1, 4096)))
        *lines, state["buffer"] = state["buffer"].split(b"\n")
        for raw in lines:
            report.feed(raw.decode("ascii", "replace").rstrip("\r"), clock())
            state["heard"] = clock()
        now, notice = clock(), ""
        if report.verdict is None:
            if now - report.begun > timeout:
                notice = "The board did not finish. q quits; the steps show how far it came."
            if report.started is None and now - report.begun > SILENCE_S:
                notice = ("Press the board's RESET button now." if manual_reset else
                          getattr(port, "silence_help", "Nothing from the board: check its power and the wires."))
            elif report.started is not None and now - state["heard"] > STUCK_S:
                notice = f"No news from the board for {now - state['heard']:.0f} s. r resets it and starts again, q quits."
        state["notice"] = notice
        return True

    def on_key(key: int, mouse) -> bool:
        report = state["report"]
        if key in (ord("q"), ord("Q")):
            return False
        stuck = report.verdict is None and clock() - state["heard"] > STUCK_S
        if key in (ord("r"), ord("R")) and (report.verdict or stuck):
            if stuck:
                reset()  # a stuck board does not read keys
            else:
                port.write(b"r")
            state["report"] = Report([t.name for t in report.tests], clock(), [b.name for b in report.benches],
                                     report.board)
            state["view"], state["heard"] = View(), clock()
        else:
            press(curses, key, report, state["view"], mouse)
        return True

    def draw(width: int, height: int) -> list[Row]:
        return frame(state["report"], state["view"], width, height, clock(), UTF8 if utf8 else ASCII,
                     state["notice"], getattr(port, "port", "") or "")

    locale.setlocale(locale.LC_ALL, "")
    try:
        curses.wrapper(lambda screen: _screen_loop(curses, screen, draw, tick, on_key))
    except KeyboardInterrupt:
        pass
    return state["report"]


def view(report: Report, title: str = "") -> None:
    """A finished (saved) run: the same panes, nothing streaming."""
    import curses

    v = View(title=title)
    end = report.ended if report.ended is not None else (report.times[-1] if report.times else 0.0)
    utf8 = "utf" in locale.getpreferredencoding(False).lower()

    def on_key(key: int, mouse) -> bool:
        if key in (ord("q"), ord("Q")):
            return False
        press(curses, key, report, v, mouse)
        return True

    locale.setlocale(locale.LC_ALL, "")
    try:
        curses.wrapper(lambda screen: _screen_loop(
            curses, screen, lambda w, h: frame(report, v, w, h, end, UTF8 if utf8 else ASCII, port="saved run"),
            lambda: True, on_key))
    except KeyboardInterrupt:
        pass

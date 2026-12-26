"""A board's board.json: its tests, their descriptions, the buses with the most
each one may be swept to, its benchmarks and how to reach it (docs/porting.md)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

DEFAULT_TIMEOUT_S = 15.0
BENCH_TIMEOUT_S = 20.0


@dataclass(frozen=True)
class Test:
    name: str
    what: str
    help: str = ""
    needs: str = ""             # external set-up: not part of --all
    timeout_s: float = DEFAULT_TIMEOUT_S
    live: bool = False          # keeps printing values after the run
    only_by_name: bool = False  # tests nothing the others do not; run only when named
    optional_hardware: str = ""  # skipped (INCOMPLETE) without it


@dataclass(frozen=True)
class Bus:
    test: str
    what: str
    unit: str
    max: int
    note: str = ""


@dataclass(frozen=True)
class Bench:
    name: str
    help: str = ""
    requires: str = ""
    timeout_s: float = BENCH_TIMEOUT_S


@dataclass(frozen=True)
class Selection:
    """A named test set for the host tools (board.json "selections"), e.g.
    all-sdmmc: --all without the SD card test. base is "all" (every test that
    needs no wiring) or "full" (every test); exclude leaves tests out."""
    name: str
    help: str = ""
    base: str = "all"
    exclude: tuple = ()
    aliases: tuple = ()


@dataclass
class Manifest:
    name: str
    project: str
    tests: list[Test]
    buses: list[Bus] = field(default_factory=list)
    benchmarks: list[Bench] = field(default_factory=list)
    selections: list[Selection] = field(default_factory=list)
    mcu: str = ""
    device_id: Optional[int] = None
    flash_address: int = 0x08000000
    flash_note: str = ""
    power_note: str = ""
    silence_help: str = "Nothing from the board: check its power and the SWD wires."
    openocd_interface: str = "interface/stlink.cfg"
    openocd_target: str = ""
    openocd_cpu: str = ""
    swd_link_base: Optional[int] = None
    swd_link_size: int = 0x2000  # RAM reserved for the link at swd_link_base
    uart_baud: int = 115200
    path: Optional[Path] = None

    @property
    def names(self) -> list[str]:
        return [test.name for test in self.tests]

    @property
    def bench_names(self) -> list[str]:
        return [bench.name for bench in self.benchmarks]

    def test(self, name: str) -> Optional[Test]:
        return next((test for test in self.tests if test.name == name), None)

    def bus_for(self, test: str) -> Optional[Bus]:
        return next((bus for bus in self.buses if bus.test == test), None)

    def select(self, wanted: Iterable[str] = (), everything: bool = False, full: bool = False,
               without: Iterable[str] = ()) -> list[str]:
        """Chosen tests in manifest order. everything: every test that needs no
        wiring; full: every test. Tests marked only_by_name come only when named."""
        wanted = list(wanted)
        unknown = [name for name in wanted if name not in self.names]
        if unknown:
            raise ValueError(f"unknown test(s) {', '.join(unknown)}; {self.name} has: {' '.join(self.names)}")
        chosen = set(wanted)
        for test in self.tests:
            if test.only_by_name:
                continue
            if full or (everything and not test.needs):
                chosen.add(test.name)
        chosen -= set(without)
        return [name for name in self.names if name in chosen]

    def selection(self, name: str) -> Optional[Selection]:
        return next((sel for sel in self.selections if name == sel.name or name in sel.aliases), None)

    def select_named(self, name: str, wanted: Iterable[str] = ()) -> list[str]:
        """The tests of a board.json selection (plus wanted), in manifest order."""
        sel = self.selection(name)
        if sel is None:
            known = " ".join(s.name for s in self.selections) or "none"
            raise ValueError(f"unknown selection '{name}'; {self.name} has: {known}")
        return self.select(wanted, everything=sel.base == "all", full=sel.base == "full", without=sel.exclude)

    def select_benches(self, wanted: Iterable[str] = (), everything: bool = False) -> list[str]:
        wanted = list(wanted)
        unknown = [name for name in wanted if name not in self.bench_names]
        if unknown:
            raise ValueError(f"unknown benchmark(s) {', '.join(unknown)}; {self.name} has: {' '.join(self.bench_names)}")
        chosen = set(self.bench_names) if everything else set(wanted)
        return [name for name in self.bench_names if name in chosen]

    def needs(self, names: Iterable[str]) -> list[str]:
        chosen = set(names)
        return [f"{test.name}: {test.needs}" for test in self.tests if test.name in chosen and test.needs]

    def timeout_for(self, names: Iterable[str], benches: Iterable[str] = ()) -> float:
        """Generous: a hung test costs up to the watchdog time until the runner moves on."""
        chosen, picked = set(names), set(benches)
        return (20.0 + sum(test.timeout_s for test in self.tests if test.name in chosen) +
                sum(bench.timeout_s for bench in self.benchmarks if bench.name in picked))


def _int(value) -> Optional[int]:
    if value is None or value == "":
        return None
    return int(value, 0) if isinstance(value, str) else int(value)


def parse(data: dict, path: Optional[Path] = None) -> Manifest:
    if data.get("schema", 1) != 1:
        raise ValueError(f"{path or 'manifest'}: schema {data.get('schema')} is newer than these tools")
    tests = [Test(name=t["name"], what=t["what"], help=t.get("help", ""), needs=t.get("needs", ""),
                  timeout_s=float(t.get("timeout_s", DEFAULT_TIMEOUT_S)), live=bool(t.get("live", False)),
                  only_by_name=bool(t.get("only_by_name", False)), optional_hardware=t.get("optional_hardware", ""))
             for t in data["tests"]]
    names = [test.name for test in tests]
    if len(set(names)) != len(names) or not 1 <= len(names) <= 16:
        raise ValueError(f"{path or 'manifest'}: 1 to 16 tests with distinct names")
    buses = [Bus(test=b["test"], what=b["what"], unit=b["unit"], max=int(b["max"]), note=b.get("note", ""))
             for b in data.get("buses", [])]
    for bus in buses:
        if bus.test not in names:
            raise ValueError(f"{path or 'manifest'}: bus '{bus.what}' names unknown test '{bus.test}'")
    benches = [Bench(name=b["name"], help=b.get("help", ""), requires=b.get("requires", ""),
                     timeout_s=float(b.get("timeout_s", BENCH_TIMEOUT_S))) for b in data.get("benchmarks", [])]
    for bench in benches:
        for needed in filter(None, bench.requires.split(",")):
            if needed.strip() not in names:
                raise ValueError(f"{path or 'manifest'}: benchmark '{bench.name}' requires unknown test '{needed}'")
    selections = []
    for sel in data.get("selections", []):
        selection = Selection(name=sel["name"], help=sel.get("help", ""), base=sel.get("base", "all"),
                              exclude=tuple(sel.get("exclude", [])), aliases=tuple(sel.get("aliases", [])))
        if selection.base not in ("all", "full"):
            raise ValueError(f"{path or 'manifest'}: selection '{selection.name}': base must be all or full")
        for name in selection.exclude:
            if name not in names:
                raise ValueError(f"{path or 'manifest'}: selection '{selection.name}' excludes unknown test '{name}'")
        taken = set(names) | {"all", "full"} | {n for s in selections for n in (s.name, *s.aliases)}
        for name in (selection.name, *selection.aliases):
            if name in taken:
                raise ValueError(f"{path or 'manifest'}: selection name '{name}' is already a test or selection")
        selections.append(selection)
    openocd = data.get("openocd", {})
    return Manifest(
        name=data["name"], project=data.get("project", data["name"]), tests=tests, buses=buses, benchmarks=benches,
        selections=selections,
        mcu=data.get("mcu", ""), device_id=_int(data.get("device_id")),
        flash_address=_int(data.get("flash_address")) or 0x08000000, flash_note=data.get("flash_note", ""),
        power_note=data.get("power_note", ""),
        silence_help=data.get("silence_help", Manifest.__dataclass_fields__["silence_help"].default),
        openocd_interface=openocd.get("interface", "interface/stlink.cfg"), openocd_target=openocd.get("target", ""),
        openocd_cpu=openocd.get("cpu", ""), swd_link_base=_int(data.get("swd_link_base")),
        swd_link_size=_int(data.get("swd_link_size")) or 0x2000,
        uart_baud=int(data.get("uart_baud", 115200)), path=path)


def load(path) -> Manifest:
    path = Path(path)
    if path.is_dir():
        path = path / "board.json"
    return parse(json.loads(path.read_text()), path)

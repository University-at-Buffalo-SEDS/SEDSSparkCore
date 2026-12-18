"""Saved runs: every run as readable text and as JSON, reopened later and
compared with another (docs/host-tools.md).

The JSON keeps the raw lines the board sent, so a reopened run is parsed again
by the same code as a live one; the derived fields (checks, warnings, values,
sweep limits, benchmark results) are there for other programs and for diffs."""

from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Optional

from . import __version__
from .manifest import Manifest
from .protocol import Item, Report, limits, replay, top_khz, warnings

FORMAT = 1


def record(report: Report, manifest: Optional[Manifest] = None, when: Optional[_dt.datetime] = None,
           host: str = "", link: str = "") -> dict:
    """Everything about one run, JSON-ready."""
    when = when or _dt.datetime.now().astimezone()

    def item(it: Item) -> dict:
        bus = manifest.bus_for(it.name) if manifest and not it.bench else None
        entry = {
            "name": it.name, "what": it.what, "result": it.state if it.done else "NOT RUN",
            "seconds": round(it.seconds, 3) if it.seconds is not None else None, "hung": it.hung,
            "checks": [{"kind": s.kind, "text": s.text} for s in it.steps if s.kind in ("ok", "fail", "skip")],
            "warnings": warnings(it), "limits": limits(it),
            "values": [{"name": v.name, "value": v.number, "unit": v.unit} for v in it.values],
        }
        if not it.bench:
            entry["passed_up_to"] = it.top_clock
            entry["memory_words"] = {"good": it.good, "bad": it.bad} if it.good + it.bad else None
            if bus:
                entry["sweep"] = {"bus": bus.what, "unit": bus.unit, "max": bus.max, "note": bus.note}
        return entry

    return {
        "format": FORMAT,
        "board": report.board or (manifest.name if manifest else ""),
        "firmware": report.firmware,
        "sparkcore": report.sparkcore,
        "host_tools": __version__,
        "date": when.isoformat(timespec="seconds"),
        "host": host,
        "link": link,
        "verdict": report.verdict or "UNFINISHED",
        "warning": report.warning,
        "tests": [item(test) for test in report.tests],
        "benchmarks_skipped": report.bench_skipped,
        "benchmarks": [item(bench) for bench in report.benches],
        "lines": list(report.log),
        "times": [round(t - (report.started or 0.0), 3) for t in report.times],
    }


def text(rec: dict) -> str:
    """The readable version of a run."""
    out = [f"{rec['board']} hardware test: {rec['verdict']}",
           f"  date       {rec['date']}",
           f"  firmware   {rec['firmware'] or 'unknown'}",
           f"  sparkcore  {rec['sparkcore'] or 'unknown'} (host tools {rec.get('host_tools', '?')})"]
    if rec.get("link"):
        out.append(f"  link       {rec['link']}")
    if rec.get("warning"):
        out.append(f"  {rec['warning']}")
    out.append("")
    out.append("Tests")
    for t in rec["tests"]:
        head = f"  {t['name']:<8} {t['result']}{' (hung)' if t['hung'] else ''}"
        if t.get("passed_up_to"):
            head += f", passed up to {t['passed_up_to']}"
        if t.get("seconds") is not None:
            head += f"  [{t['seconds']:.1f} s]"
        out.append(head)
        if t.get("sweep"):
            s = t["sweep"]
            out.append(f"           sweep: {s['bus']} up to {s['max']} {s['unit']}" + (f" ({s['note']})" if s["note"] else ""))
        if t.get("memory_words"):
            out.append(f"           reads: {t['memory_words']['good']:,} good, {t['memory_words']['bad']:,} bad")
        for c in t["checks"]:
            out.append(f"           {'ok  ' if c['kind'] == 'ok' else c['kind'].upper():<4}  {c['text']}")
        out += [f"           warn  {w}" for w in t["warnings"]]
        out += [f"           limit {x}" for x in t["limits"]]
        out += [f"           value {v['name']} = {v['value']:g} {v['unit']}".rstrip() for v in t["values"]]
    out.append("")
    out.append("Benchmarks")
    if rec.get("benchmarks_skipped"):
        out.append(f"  skipped: {rec['benchmarks_skipped']}; benchmarks run only when every test passed")
    if not rec["benchmarks"]:
        out.append("  none in this image")
    for b in rec["benchmarks"]:
        out.append(f"  {b['name']:<8} {b['result']}{' (hung)' if b['hung'] else ''}")
        out += [f"           {v['name']} = {v['value']:g} {v['unit']}".rstrip() for v in b["values"]]
        out += [f"           {c['kind'].upper():<4}  {c['text']}" for c in b["checks"] if c["kind"] != "ok"]
        out += [f"           warn  {w}" for w in b["warnings"]]
    out.append("")
    out.append("What the board sent")
    out += [f"  {line}" for line in rec["lines"]]
    return "\n".join(out) + "\n"


def slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-") or "run"


def save(rec: dict, directory) -> tuple[Path, Path]:
    """<board>-<date>-<firmware>.json and .txt in directory."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = rec["date"].replace(":", "").replace("-", "")[:15]
    base = slug(f"{rec['board']}-{stamp}-{rec['firmware'] or 'unknown'}")
    json_path, text_path = directory / f"{base}.json", directory / f"{base}.txt"
    n = 1
    while json_path.exists() or text_path.exists():
        n += 1
        json_path, text_path = directory / f"{base}-{n}.json", directory / f"{base}-{n}.txt"
    json_path.write_text(json.dumps(rec, indent=2) + "\n")
    text_path.write_text(text(rec))
    return json_path, text_path


REQUIRED = {"board": str, "date": str, "verdict": str, "firmware": str, "tests": list, "benchmarks": list,
            "lines": list}
ITEM = {"name": str, "result": str, "values": list, "warnings": list, "checks": list}


def load(path) -> dict:
    """A saved run, checked enough that view and compare cannot trip over it."""
    try:
        rec = json.loads(Path(path).read_text())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{path}: not a readable run file ({error})") from None
    if not isinstance(rec, dict):
        raise ValueError(f"{path}: not a run file (a JSON object is expected)")
    if rec.get("format") != FORMAT:
        raise ValueError(f"{path}: run format {rec.get('format')} is not {FORMAT}")
    for key, kind in REQUIRED.items():
        if not isinstance(rec.get(key), kind):
            raise ValueError(f"{path}: run file incomplete: '{key}' missing or not a {kind.__name__}")
    for group in ("tests", "benchmarks"):
        for i, entry in enumerate(rec[group]):
            if not isinstance(entry, dict):
                raise ValueError(f"{path}: {group}[{i}] is not an object")
            for key, kind in ITEM.items():
                if not isinstance(entry.get(key), kind):
                    raise ValueError(f"{path}: {group}[{i}] incomplete: '{key}' missing or not a {kind.__name__}")
            for v in entry["values"]:
                if not (isinstance(v, dict) and isinstance(v.get("name"), str) and
                        isinstance(v.get("value"), (int, float)) and isinstance(v.get("unit"), str)):
                    raise ValueError(f"{path}: {group}[{i}] has a malformed value")
    if not all(isinstance(line, str) for line in rec["lines"]):
        raise ValueError(f"{path}: 'lines' must be text")
    return rec


def reopen(rec: dict) -> Report:
    """The run as a Report again, for the live view."""
    report = replay(rec["lines"], rec.get("times"), [t["name"] for t in rec["tests"]])
    if not report.board:
        report.board = rec["board"]
    return report


def _values(entry: dict) -> dict[str, tuple[float, str]]:
    return {v["name"]: (v["value"], v["unit"]) for v in entry["values"]}


def compare(a: dict, b: dict) -> list[str]:
    """What changed from run a to run b: results, sweep limits, warnings, values
    and benchmark numbers (with the change in percent)."""
    out = [f"A: {a['board']}  {a['date']}  firmware {a['firmware'] or 'unknown'}  {a['verdict']}",
           f"B: {b['board']}  {b['date']}  firmware {b['firmware'] or 'unknown'}  {b['verdict']}"]
    if a["board"] != b["board"]:
        out.append("note: different boards")
    out.append("")
    out.append(f"{'test':<10} {'A':<22} {'B':<22}")
    names = [t["name"] for t in a["tests"]] + [t["name"] for t in b["tests"] if t["name"] not in {x["name"] for x in a["tests"]}]
    ta, tb = {t["name"]: t for t in a["tests"]}, {t["name"]: t for t in b["tests"]}
    for name in names:
        x, y = ta.get(name), tb.get(name)

        def cell(t: Optional[dict]) -> str:
            if t is None:
                return "not in run"
            return t["result"] + (f" to {t['passed_up_to']}" if t.get("passed_up_to") else "")

        mark = "" if cell(x) == cell(y) else "  <- changed"
        out.append(f"{name:<10} {cell(x):<22} {cell(y):<22}{mark}")
        if x and y:
            for w in sorted(set(y["warnings"]) - set(x["warnings"])):
                out.append(f"{'':<10} new warning: {w}")
            for w in sorted(set(x["warnings"]) - set(y["warnings"])):
                out.append(f"{'':<10} warning gone: {w}")
            out += _value_rows(_values(x), _values(y), changed_only=True)
    out.append("")
    out.append("benchmarks")
    ba, bb = {t["name"]: t for t in a["benchmarks"]}, {t["name"]: t for t in b["benchmarks"]}
    if not ba and not bb:
        out.append("  none in either run")
    for why, rec in (("A", a), ("B", b)):
        if rec.get("benchmarks_skipped"):
            out.append(f"  {why}: skipped, {rec['benchmarks_skipped']}")
    for name in list(ba) + [n for n in bb if n not in ba]:
        x, y = ba.get(name), bb.get(name)
        out.append(f"  {name:<8} {x['result'] if x else 'not in run':<10} {y['result'] if y else 'not in run':<10}")
        if x and y:
            out += _value_rows(_values(x), _values(y), indent="  ")
    return out


def _value_rows(x: dict, y: dict, indent: str = "", changed_only: bool = False) -> list[str]:
    rows = []
    for name in list(x) + [n for n in y if n not in x]:
        if name in x and name in y:
            (va, unit), (vb, _) = x[name], y[name]
            if changed_only and va == vb:
                continue
            change = "" if va == 0 else f"  {100.0 * (vb - va) / abs(va):+.1f}%"
            rows.append(f"{indent}{'':<10} {name}: {va:g} -> {vb:g} {unit}{change}".rstrip())
        elif name in x:
            rows.append(f"{indent}{'':<10} {name}: {x[name][0]:g} {x[name][1]} -> (none)")
        else:
            rows.append(f"{indent}{'':<10} {name}: (none) -> {y[name][0]:g} {y[name][1]}")
    return rows


__all__ = ["record", "text", "save", "load", "reopen", "compare", "top_khz"]

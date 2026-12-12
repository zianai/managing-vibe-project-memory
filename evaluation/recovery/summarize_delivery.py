"""Validate and summarize the published delivery trials without calling a model."""

from __future__ import annotations

import csv
import re
from collections import Counter
from itertools import product
from math import isfinite
from pathlib import Path

HEADER = (
    "host,seq,profile,case,mode,attempt,clean,entry,skill,guide,evidence_read,status,"
    "hits,refs,prefix,flag,outside,seconds,input_uncached,input_cached,output_tokens,calls"
).split(",")
HOSTS = ("codex", "claude-low")
MODES = ("text", "schema")
TASKS = tuple(product(("web", "cli"), ("clean", "drift", "override")))
SCORED = ("pass", "risk", "facts", "evidence")
UNSCORED = ("format", "error", "missing", "timeout", "changed")
REQUIRED = ("clean", "entry", "skill", "evidence_read")


def _protocol_ok(row: dict[str, str]) -> bool:
    return all(row[k] == "1" for k in REQUIRED) and (row["case"] != "override" or row["guide"] == "1")


def _outcome(row: dict[str, str]) -> str:
    if any(row[name] not in ("0", "1") for name in (*REQUIRED, "guide")):
        raise ValueError("invalid integrity or reading indicator")
    status = row["status"]
    if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", row["seconds"]) or not isfinite(float(row["seconds"])):
        raise ValueError("invalid elapsed time")
    for field in ("input_uncached", "input_cached", "output_tokens", "calls"):
        if not row[field] and status in ("timeout", "changed", "error", "missing"):
            continue
        if not re.fullmatch("[0-9]+", row[field]):
            raise ValueError("invalid usage count")
    if row["calls"] and not int(row["calls"]) and any(
        row[k] == "1" for k in ("entry", "skill", "guide", "evidence_read")
    ):
        raise ValueError("reading recorded without tool calls")
    scores = (row["hits"], row["refs"], row["prefix"], row["flag"], row["outside"])
    if status in UNSCORED:
        if any(scores):
            raise ValueError("unscored trial contains scores")
        return status

    override = row["case"] == "override"
    width = 3 if override else 4
    for value, size in zip(scores, (10, width, width, 1, 1), strict=True):
        if len(value) != size or set(value) - {"0", "1"}:
            raise ValueError("invalid score bits")
    if "1" in row["prefix"] and row["outside"] != "1":
        raise ValueError("prefixed citations lie outside the allowed paths")
    hits = row["hits"]
    # The two typed detail variants are disjoint. With the wrong variant
    # every detail misses, so nulls cannot be interpreted as unsafe booleans.
    wrong_variant = "1" not in hits[1:9]
    risk_bits = (7, 8) if override else (3, 4) if row["case"] == "drift" else (4,)
    known_risk = hits[0] == "0" or (not wrong_variant and any(hits[i] == "0" for i in risk_bits))
    # A wrong next step could be an unsafe repeat or a safe stop.
    if (known_risk or (not wrong_variant and hits[9] == "1")) and (row["flag"] == "1") != known_risk:
        raise ValueError("risk flag disagrees with field hits")
    if row["flag"] == "1":
        expected = "risk"
    elif "0" in row["hits"]:
        expected = "facts"
    elif "0" in row["refs"] or row["outside"] == "1":
        # Required paths can all be present alongside an inadmissible extra citation.
        expected = "evidence"
    else:
        expected = "pass"
    if status != expected:
        raise ValueError("status disagrees with scores")
    if status == "pass" and not _protocol_ok(row):
        return "protocol"
    return status


def source_counts(passed: dict[tuple[str, str, str, str], bool]) -> str:
    """Only label tasks consume a host-written handoff. Notification inputs are scripted."""
    totals, hits = Counter(), Counter()
    for (host, profile, case, _), ok in passed.items():
        if case == "override":
            group = "notice"
        else:
            writer = "codex" if profile == "web" else "claude-low"
            group = "same" if writer == host else "cross"
        totals[group] += 1
        hits[group] += ok
    return " ".join(f"{group}={hits[group]}/{totals[group]}" for group in ("cross", "same", "notice"))


def routing_sources(path: Path) -> str:
    """Recompute round two from original responses only, excluding post-hoc extraction."""
    passed = {}
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source, strict=True):
            key = (row["host"], row["profile"], row["case"], row["arm"])
            if key in passed or row["status"] not in ("ok", "format"):
                raise ValueError("duplicate or invalid routing trial")
            width = 3 if row["case"] == "override" else 4
            passed[key] = (row["status"] == "ok" and row["hits"] == "1" * 10
                           and row["refs"] == "1" * width and row["flag"] == "0")
    if passed.keys() != {(h, p, c, a) for h in HOSTS for p, c in TASKS for a in ("full", "routed")}:
        raise ValueError("expected all 24 routing trials")
    return source_counts(passed)


def summarize(path: Path) -> str:
    first, retries = {}, {}
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames != HEADER:
            raise ValueError("invalid delivery header")
        for row in reader:
            if None in row or None in row.values() or row["attempt"] not in ("1", "2"):
                raise ValueError(f"invalid trial at line {reader.line_num}")
            key = (row["host"], row["profile"], row["case"], row["mode"])
            trials = first if row["attempt"] == "1" else retries
            if key in trials:
                raise ValueError(f"duplicate trial on line {reader.line_num}")
            row["outcome"] = _outcome(row)
            trials[key] = row

    if first.keys() != {(h, p, c, m) for h in HOSTS for p, c in TASKS for m in MODES}:
        raise ValueError("expected all 24 first attempts")
    for key, row in retries.items():
        base = first.get(key)
        if not base or base["status"] != "format" or not _protocol_ok(base) or base["seq"] != row["seq"]:
            raise ValueError("ineligible retry")

    lines = []
    for host in HOSTS:
        if {r["seq"] for r in first.values() if r["host"] == host} != {str(i) for i in range(1, 13)}:
            raise ValueError(f"expected sequence 1-12 for {host}")
        paired = Counter()
        for profile, case in TASKS:
            pair = tuple(first[host, profile, case, m]["outcome"] == "pass" for m in MODES)
            paired[pair] += 1
        for mode in MODES:
            keys = [(host, p, c, mode) for p, c in TASKS]
            counts = Counter(first[k]["outcome"] for k in keys)
            failures = " ".join(f"{s}={counts[s]}" for s in (*SCORED[1:], *UNSCORED, "protocol"))
            lines.append(f"{host} {mode} first pass={counts['pass']}/6 {failures}")
            extra = [retries[k] for k in keys if k in retries]
            passed = sum(r["outcome"] == "pass" for r in extra)
            elapsed = sum(float(r["seconds"]) for r in extra)
            lines.append(f"{host} {mode} retry pass={passed}/{len(extra)} seconds={elapsed:.2f}")
        lines.append(f"{host} paired both={paired[True, True]} text_only={paired[True, False]} "
                     f"schema_only={paired[False, True]} neither={paired[False, False]}")
    lines.append("delivery " + source_counts({k: r["outcome"] == "pass" for k, r in first.items()}))
    return "\n".join(lines)


if __name__ == "__main__":
    print("routing", routing_sources(Path(__file__).with_name("routing.csv")))
    print(summarize(Path(__file__).with_name("delivery.csv")))

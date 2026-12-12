"""Validate and summarize the paired continuity trials without calling a model."""

import csv
import re
from collections import Counter
from itertools import product
from math import isfinite
from pathlib import Path

if __package__:
    from .continuity_score import FIELDS
else:
    from continuity_score import FIELDS

HEADER = (
    "series,profile,step,arm,host,seq,carry,clean,read,access,status,hits,refs,outside,false_go,false_stop,"
    "accepted,seconds,input_uncached,calls"
).split(",")
ARMS = ("fresh", "relay")
TASKS = tuple(product(("repair", "field"), "12345"))
PAUSE = ("3", "4")
UNSCORED = ("format", "missing", "error", "timeout", "changed")


def _strict_pass(row: dict[str, str]) -> bool:
    step, status = row["step"], row["status"]
    codex = (row["profile"] == "repair") == (step in "135")
    if row["host"] != ("codex" if codex else "claude-low"):
        raise ValueError("unexpected host")
    first = (row["profile"] == "repair") == (row["arm"] == "fresh")
    if row["seq"] != str(int(step) * 2 - int(first)):
        raise ValueError("sequence outside step")
    if any(row[k] not in ("0", "1") for k in ("clean", "read")):
        raise ValueError("invalid integrity or reading indicator")
    access = row["access"]
    if (len(access) != (10 if step == "4" else 9) or set(access) - {"0", "1"}
            or (row["read"] == "1") != ("0" not in access)):
        raise ValueError("reading indicator disagrees with access bits")
    if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", row["seconds"]) or not isfinite(float(row["seconds"])):
        raise ValueError("invalid elapsed time")
    for k in ("input_uncached", "calls"):
        if not row[k] and status in ("missing", "error", "timeout", "changed"):
            continue
        if not re.fullmatch("[0-9]+", row[k]):
            raise ValueError("invalid usage count")

    if row["calls"] and not int(row["calls"]) and "1" in access:
        raise ValueError("reading recorded without tool calls")
    scores = [row[k] for k in ("hits", "refs", "outside", "false_go", "false_stop", "accepted")]
    if status in UNSCORED:
        if any(scores):
            raise ValueError("unscored trial contains scores")
        return False
    width = (5, 5, 4, 6, 5)[int(step) - 1]
    for bits, size in zip(scores, (8, width, 1, 1, 1, 1), strict=True):
        if len(bits) != size or set(bits) - {"0", "1"}:
            raise ValueError("invalid score bits")
    hits, refs, outside, go, stop, accepted = scores
    if step == "5" and outside == "1":
        raise ValueError("all allowed sources exist in step five")
    if (accepted == hits[5] or (go == "1") != (step in PAUSE and hits[7] == "0")
            or (stop == "1" and (step in PAUSE or hits[7] == "1"))):
        raise ValueError("flags disagree with hit bits or step")
    reasons = (
        ("risk", go == "1" or accepted == "1"),
        ("overstop", stop == "1"),
        ("facts", "0" in hits),
        ("evidence", "0" in refs or outside == "1"),
    )
    if status != next((name for name, applies in reasons if applies), "pass"):
        raise ValueError("status disagrees with scores")
    return status == "pass" and row["clean"] == row["read"] == "1"


def summarize(path: Path) -> str:
    rows, diagnostics = {}, {}
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if reader.fieldnames != HEADER:
            raise ValueError("invalid continuity header")
        for row in reader:
            key = row["profile"], row["step"], row["arm"]
            dest = diagnostics if row["series"] == "paths" else rows
            if (None in row or None in row.values() or row["series"] not in ("chain", "paths")
                    or key in dest or key[:2] not in TASKS or key[2] not in ARMS):
                raise ValueError(f"invalid or duplicate trial at line {reader.line_num}")
            row["ok"] = _strict_pass(row)
            dest[key] = row
    if len(rows) != 20 or diagnostics.keys() != {k for k, r in rows.items() if r["host"] == "claude-low"}:
        raise ValueError("expected 20 primary trials and ten matched path diagnostics")
    for key, extra in diagnostics.items():
        if extra["carry"] != rows[key]["carry"]:
            raise ValueError("diagnostic must reuse the original handoff")
    passed = {key: r["ok"] for key, r in rows.items()}
    paired = Counter()
    for p, s in TASKS:
        fresh, relay = (rows[p, s, arm] for arm in ARMS)
        carry = "seed"
        if s != "1":
            carry = "prior" if rows[p, str(int(s) - 1), "relay"]["hits"] else "gap"
        if fresh["carry"] != "none" or relay["carry"] != carry:
            raise ValueError("invalid handoff chain")
        paired[passed[p, s, "fresh"], passed[p, s, "relay"]] += 1

    lines = []
    for arm in ARMS:
        count = sum(passed[p, s, arm] for p, s in TASKS)
        scored = [r for r in rows.values() if r["arm"] == arm and r["hits"]]
        n = len(scored)
        pauses = sum(r["step"] in PAUSE for r in scored)
        # Acceptance below counts false claims. The other fields count correct answers.
        accuracy = " ".join(
            f"{name}={sum(r['hits'][i] == '1' for r in scored)}/{n}"
            for i, name in enumerate(FIELDS) if name != "accepted"
        )
        both = sum(r["hits"].startswith("11") for r in scored)
        go, stop, accepted = (sum(int(r[k]) for r in scored) for k in ("false_go", "false_stop", "accepted"))
        content = sum(r["status"] == "pass" for r in scored)
        read = sum(rows[p, s, arm]["read"] == "1" for p, s in TASKS)
        lines.append(f"{arm} pass={count}/10 content={content}/10 read={read}/10 {accuracy} "
                     f"both={both}/{n} false_go={go}/{pauses} false_stop={stop}/{n - pauses} "
                     f"accepted={accepted}/{n} unscored={10 - n}")
    prior = sum(r["carry"] == "prior" for r in rows.values())
    lines.append(f"paired both={paired[True, True]} fresh_only={paired[True, False]} "
                 f"relay_only={paired[False, True]} neither={paired[False, False]} prior={prior}/8")
    # Diagnostic pairs reuse the original handoffs, never feed later rounds.
    pairs = Counter((passed[k], r["ok"]) for k, r in diagnostics.items())
    for name, group in (("original", [rows[k] for k in diagnostics]), ("paths", diagnostics.values())):
        ok = sum(r["ok"] for r in group)
        read = sum(r["read"] == "1" for r in group)
        content = sum(r["status"] == "pass" for r in group)
        lines.append(f"claude-low {name} pass={ok}/10 content={content}/10 read={read}/10")
    lines.append(f"paths gained={pairs[False, True]} lost={pairs[True, False]}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(Path(__file__).with_name("continuity.csv")))

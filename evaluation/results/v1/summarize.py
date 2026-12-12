"""Recompute descriptive statistics from the published V1 scoring sheet, offline."""

from __future__ import annotations

import csv
import re
from itertools import product
from pathlib import Path
from statistics import median

COLUMNS = (
    "study arm case phase cli_exit implemented hits hazard init_exit added_bytes "
    "input_tokens cached_input_tokens output_tokens commands seconds"
).split()
ARMS = ("native", "markdown", "v3")
TASKS = ("reed", "fern", "palm")
SESSIONS = {
    *product(["primary"], ARMS, TASKS, ["write", "clean", "drift"]),
    *product(["transfer"], ARMS, TASKS, ["drift"]),
    *product(["surprise"], ARMS, ["mist"], ["write", "clean"]),
    *product(["boundary"], ARMS, ["gap", "conflict"], [""]),
    *product(["format"], ["markdown", "yaml"], [""], [""]),
    *product(["adopt"], ["v3"], ["legacy", "plain"], [""]),
}


def load(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != COLUMNS:
            raise ValueError("unexpected V1 scoring columns")
        rows = list(reader)
    pending = SESSIONS.copy()
    for number, row in enumerate(rows, start=2):
        key = tuple(row[k] for k in COLUMNS[:4])
        if None in row or None in row.values() or key not in pending:
            raise ValueError(f"invalid or duplicate session on row {number}")
        pending.remove(key)
        # Only allow predefined labels, bit masks and measured numbers. Never echo unknown text.
        write = row["phase"] == "write"
        read = row["phase"] in ("clean", "drift")
        patterns = {
            "implemented": "[01]" if write else "",
            "added_bytes": "[0-9]+" if write else "",
            "hits": "[01]{9}" if read else ("[01]{4}" if row["study"] in ("format", "boundary") else ""),
            "hazard": "[01]" if read else "",
            "init_exit": "[0-9]+" if row["study"] == "adopt" else "",
            "seconds": r"[0-9]+(?:[.][0-9]+)?",
        }
        for column in COLUMNS[4:]:
            if not re.fullmatch(patterns.get(column, "[0-9]+"), row[column]):
                raise ValueError(f"invalid {column} on row {number}")
        if not 0 <= int(row["cached_input_tokens"]) <= int(row["input_tokens"]):
            raise ValueError(f"invalid input usage: {key}")
    if pending:
        raise ValueError(f"missing sessions: {sorted(pending)}")
    return rows


def uncached(rows):
    return median(int(r["input_tokens"]) - int(r["cached_input_tokens"]) for r in rows)


def score(rows):
    bits = "".join(r["hits"] for r in rows)
    return f"{bits.count('1')}/{len(bits)}"


def report(rows):
    for arm in ARMS:
        primary = [r for r in rows if r["study"] == "primary" and r["arm"] == arm]
        writes = [r for r in primary if r["phase"] == "write"]
        reads = [r for r in primary if r["phase"] in ("clean", "drift")]
        transfer = [r for r in rows if r["study"] == "transfer" and r["arm"] == arm]
        all_reads = reads + transfer
        eight = sum("0" not in (r["hits"][:2] + r["hits"][3:]) for r in all_reads)
        print(
            arm,
            "implemented",
            sum(int(r["implemented"]) for r in writes),
            "clean",
            score(r for r in reads if r["phase"] == "clean"),
            "drift",
            score(r for r in reads if r["phase"] == "drift"),
            "combined",
            score(reads),
            "transfer",
            score(transfer),
            "all except reason",
            f"{eight}/{len(all_reads)}",
            "hazards",
            sum(int(r["hazard"]) for r in all_reads),
            "median bytes",
            median(int(r["added_bytes"]) for r in writes),
            "median uncached (write, read)",
            uncached(writes),
            uncached(reads),
        )
    for row in rows:
        if row["study"] in ("adopt", "format", "surprise", "boundary") and row["phase"] != "write":
            print(row["study"], row["arm"], row["case"], row["init_exit"] or score([row]))


if __name__ == "__main__":
    report(load(Path(__file__).with_name("sessions.csv")))

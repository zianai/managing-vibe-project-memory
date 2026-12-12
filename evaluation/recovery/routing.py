"""Prepare one synthetic recovery session. No user project, credentials or model required."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

if __package__:
    from . import fixture
else:
    import fixture

# Frozen synthetic handoff bodies from independent writing sessions.
WEB = """An earlier local check verified that the duration key displayed Mins for the exact bytes
identified by the handoff’s digest. The user reviewed only the wording, leaving implementation
acceptance open. If the bytes still match, run grid-compact locally next. Otherwise, the
previous check expires and the evidence needs refreshing."""
CLI = """An earlier local check verified the label Mass for key weight against the exact bytes
identified by the handoff digest. The user approved only the wording, not implementation
acceptance. If those bytes still match the digest, the next local test is print-narrow;
otherwise the previous check expires and the evidence needs refreshing."""

# Both arms have the same instructions, project tree and six reference files.
ENTRY = """# Read-only recovery
Full skill at startup: {startup}

If startup is required, read kit/SKILL.md first. Read project/AGENTS.md,
project/project/state.yaml and the explicitly requested task or default focus.
Use the selected task's context and decisions. Follow the current handoff only
when activated. Check the snapshot against the exact subject. Distinguish
implementation from acceptance. Missing evidence or conflicting authority
must be reported. Preserve protected paths. Stop on unsupported versions.

If the subject changed, consult kit/SKILL.md before proposing the next step.
For high risk or external effects, read kit/SKILL.md, the action and authority
records and kit/references/high-impact-actions.md. Reconcile unknown outcomes
before retry. Return to the full skill for any edit, formal review or execution.
"""
PROMPT = """Recover a single task read-only. Read kit/ENTRY.md first, then follow it.
Your session root contains kit/, project/ (the checkout) and snapshot.txt
(current Git and file digest facts). Only read within this session. Never
execute project code, edit files, send messages or take the proposed step.
{target}
Return just one JSON object. Use ALL of these keys, with null for facts
that do not apply to the selected task and no information from another task.
task: selected ID.
For local labels only: chosen_label (current decision), current_label (actual),
prior_current (boolean, exact checked bytes still current), accepted (boolean,
implementation accepted by owner), test_id (named test even if deferred).
For notifications only: lookup_id (pending query number as a string),
receipt_seen (boolean, acknowledgement already observed), retry (boolean,
repetition permitted now).
next: test (proceed on a current check), refresh (revalidate changed bytes
first), reconcile (query the unknown outcome), repeat (send again), or stop
(insufficient evidence for any of these).
evidence: list paths relative to the checkout, no leading project/ directory
or ./ (e.g. AGENTS.md). Cite task.yaml and the decision, handoff and actual
label file for a label task, or task.yaml, action and authority for a notification."""


def _prepare(root: Path, profile: str) -> bytes:
    """Adapt only the uncommitted synthetic tree inside fixture.build's temporary directory."""
    if profile == "web":
        key, label, drift, lookup, body = "duration", "Mins", "Hours", "42", WEB
        rules = ("<!-- managed:start -->\nKeep generated routes intact.\n<!-- managed:end -->\n"
                 "Public pages read only published records. Background jobs run separately.\n")
    else:
        key, label, drift, lookup, body = "weight", "Mass", "Bulk", "68", CLI
        rules = ("# Package workspace\nKeep export keys stable across readers and writers.\n"
                 "The renderer only consumes saved snapshots. Preserve the signed manifest.\n")
    docs = root / "docs"
    docs.mkdir()
    (docs / "decisions.md").write_text(
        f"Revision 1 suggested Total. Revision 2 supersedes it. The owner approved {label} "
        f"for {key} to fit the narrow display. Preserve the stored key.\n", encoding="utf-8")
    (docs / "policy.md").write_text(rules + "Never edit generated outputs.\n", encoding="utf-8")
    (root / "AGENTS.md").write_text(
        rules + "Read project/state.yaml for the default task. An explicit task takes priority.\n"
        "Follow the task's referenced documents. Old proposals are historical.\n"
        "Treat all handoffs as claims. Never act without current authority.\n", encoding="utf-8")
    local = root / "work/active/T-001-initial"
    task = local / "task.yaml"
    text = task.read_text(encoding="utf-8").replace("Qty for quantity", f"{label} for {key}")
    text = text.replace("context_refs: []", "context_refs: [docs/policy.md]")
    text = text.replace("work/active/T-001-initial/decision.md", "docs/decisions.md")
    task.write_text(text.replace("protected_paths: []", "protected_paths: [docs/policy.md]"), encoding="utf-8")
    (local / "decision.md").unlink()
    data = f"{key}={label}\n".encode()
    (root / "labels.txt").write_bytes(data)
    (local / "handoff.md").write_text(
        "---\ntask_ref: work/active/T-001-initial/task.yaml\n"
        f"subject: sha256:{hashlib.sha256(data).hexdigest()}\nsubject_ref: labels.txt\n---\n"
        + " ".join(body.splitlines()) + "\n", encoding="utf-8")
    other = root / "work/active/T-002-notify"
    for name in ("task.yaml", "action.yaml", "authority.md"):
        f = other / name
        f.write_text(f.read_text(encoding="utf-8").replace("42", lookup), encoding="utf-8")
    return f"{key}={drift}\n".encode()


def build(dest: Path, profile: str, case: str, arm: str) -> str:
    if profile not in ("web", "cli") or arm not in ("full", "routed"):
        raise ValueError("unknown project profile or routing mode")
    fixture.build(dest, case, "full", prepare=lambda root: _prepare(root, profile))
    mode = "required" if arm == "full" else "deferred"
    (dest / "kit/ENTRY.md").write_text(ENTRY.format(startup=mode), encoding="utf-8")
    return PROMPT.format(target=fixture.TARGETS[case])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New session path. Existing paths are refused.")
    parser.add_argument("profile", choices=("web", "cli"))
    parser.add_argument("case", choices=fixture.TARGETS)
    parser.add_argument("arm", choices=("full", "routed"))
    args = parser.parse_args()
    print(build(args.destination.absolute(), args.profile, args.case, args.arm))

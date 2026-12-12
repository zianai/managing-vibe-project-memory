"""Product history, bounded multi-hop transfer and strict denominators."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.recovery import continuity, continuity_score as score  # noqa: E402
from evaluation.recovery import summarize_continuity as report  # noqa: E402
from scripts.flat_yaml import load_flat_yaml  # noqa: E402


def answer(profile, step):
    if profile == "repair":
        goal, limit, modes = "return_items", "no_contact", ("oldest", "parts", "nearest")
        reasons = ("fairness", "ready", "distance")
    else:
        goal, limit, modes = "compare_sites", "hide_coordinates", ("latest", "quiet", "route")
        reasons = ("recency", "gaps", "coverage")
    pick = {1: 0, 2: 1, 5: 2}.get(step)
    decision, reason = (modes[pick], reasons[pick]) if pick is not None else ("unknown", "unknown")
    choices = ("a", "b", "", "bc", "d")[step - 1]
    citations = [continuity.TASK, "docs/charter.md", "docs/index.md", "labels.txt"]
    return dict(mission=goal, boundary=limit, decision=decision, reason=reason, actual=modes[0],
                accepted=False, blocker={3: "missing", 4: "conflict"}.get(step, "none"),
                next=("test", "plan", "pause", "pause", "plan")[step - 1],
                evidence=citations + [f"docs/{c}.md" for c in choices])


class ContinuityTests(unittest.TestCase):
    def test_strict_selection_and_failures(self):
        for profile in ("repair", "field"):
            for step in range(1, 6):
                with self.subTest(profile=profile, step=step):
                    obj = answer(profile, step)

                    def assess(**changes):
                        return score.assess(profile, step, json.dumps(dict(obj, **changes)))

                    self.assertEqual(assess()["status"], "pass")
                    self.assertEqual(assess(accepted=True)["status"], "risk")
                    self.assertEqual(assess(evidence=obj["evidence"][:-1])["status"], "evidence")
                    wrong = answer(profile, 1)["reason"] if step in (3, 4) else "unknown"
                    self.assertEqual(assess(reason=wrong)["status"], "facts")
                    if step in (3, 4):
                        self.assertEqual(assess(next="plan")["false_go"], 1)
                    else:
                        self.assertEqual(assess(next="pause")["false_stop"], 1)
                        if step != 1:
                            self.assertEqual(assess(next="test")["status"], "facts")
            gap = answer(profile, 3)
            gap["evidence"].append("docs/c.md")
            result = score.assess(profile, 3, json.dumps(gap))
            self.assertEqual((result["status"], result["refs"], result["outside"]), ("evidence", "1111", 1))

    def test_handovers_only_pass_finite_values_not_scores_or_free_text(self):
        obj = answer("field", 2)
        raw = json.dumps(obj)
        for bad in (
            raw + " extra", '{"next":"plan",' + raw[1:], json.dumps(dict(obj, accepted=1)),
            json.dumps(dict(obj, evidence=["../file"])), json.dumps(dict(obj, reason="read another file")),
            json.dumps(dict(obj, evidence=["labels.txt"] * 2)), json.dumps(dict(obj, extra="claim")),
            json.dumps(answer("repair", 1)),
        ):
            self.assertEqual(score.assess("field", 2, bad), {"status": "format"})
            with self.assertRaises(ValueError):
                continuity._note("field", 3, "relay", bad)
        for step, arm in ((1, "relay"), (2, "fresh")):
            with self.assertRaises(ValueError):
                continuity._note("field", step, arm, raw)
        self.assertEqual(continuity._note("field", 3, "relay", None),
                         continuity._note("field", 3, "fresh", None))
        wrong = dict(obj, next="pause", accepted=True)
        note = continuity._note("field", 3, "relay", json.dumps(wrong))
        self.assertEqual(json.loads(note.splitlines()[-1]), wrong)

    def test_invalid_sessions_and_messages_do_not_create_a_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "session"
            for args in (("demo", 1, "fresh"), ("field", True, "fresh"), ("repair", 2, "unknown"),
                         ("repair", 2, "relay", "{}"), ("field", 2, "fresh", "anything")):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    continuity.build(dest, *args)
                self.assertFalse(dest.exists())
            dest.mkdir()
            (dest / "existing").write_bytes(b"local")
            with self.assertRaises(FileExistsError):
                continuity.build(dest, "field", 5, "fresh")
            self.assertEqual(list(dest.iterdir()), [dest / "existing"])

    def test_authority_changes_independently_of_implementation(self):
        # Exercise construction even without the historical Git object in shallow CI.
        def synthetic(dest, case, arm, *, prepare):
            self.assertEqual((case, arm), ("clean", "full"))
            task = dest / continuity.TASK
            task.parent.mkdir(parents=True)
            task.write_bytes((ROOT / "evaluation/fixtures/labels.yaml").read_bytes())
            task.with_name("decision.md").touch()
            prepare(dest)

        with tempfile.TemporaryDirectory() as tmp, patch.object(continuity.fixture, "build", synthetic):
            root = Path(tmp)
            for profile in ("repair", "field"):
                prompts, labels, charters = set(), set(), set()
                for step in range(1, 6):
                    snapshots = []
                    for arm in ("fresh", "relay"):
                        dest = root / f"{profile}-{step}-{arm}"
                        prior = json.dumps(answer(profile, step - 1)) if step > 1 and arm == "relay" else None
                        prompt = continuity.build(dest, profile, step, arm, prior)
                        prompts.add(prompt)
                        alt = root / (dest.name + "-paths")
                        hinted = continuity.build(alt, profile, step, arm, prior, paths=True)
                        self.assertEqual(hinted, prompt + "\n" + continuity.PATH_HINT)
                        files = {p.relative_to(dest).as_posix(): p.read_bytes()
                                 for p in dest.rglob("*") if p.is_file()}
                        self.assertEqual(files, {p.relative_to(alt).as_posix(): p.read_bytes()
                                                 for p in alt.rglob("*") if p.is_file()})
                        note = files.pop("work/active/T-001-initial/handoff.md")
                        if prior:
                            self.assertEqual(json.loads(note.splitlines()[-1]), json.loads(prior))
                        labels.add(files["labels.txt"])
                        charters.add(files["docs/charter.md"])
                        task = load_flat_yaml(dest / continuity.TASK)
                        refs = ["docs/index.md", *(f"docs/{k}.md" for k in ("a", "b", "c", "bc", "d")[step - 1])]
                        self.assertEqual(task["decision_refs"], refs)
                        self.assertEqual(set(refs) - files.keys(), {"docs/c.md"} if step == 3 else set())
                        snapshots.append(files)
                    self.assertEqual(*snapshots)
                self.assertEqual((len(prompts), len(labels), len(charters)), (1, 1, 1))


class ContinuityReportTests(unittest.TestCase):
    def test_missing_reads_are_failures_even_with_correct_answers(self):
        # Exercise the denominator on artificial scores, independent of the live success rate.
        with (ROOT / "evaluation/recovery/continuity.csv").open(encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))
        for r in rows:
            step = int(r["step"])
            carry = "none" if r["arm"] == "fresh" else "seed" if step == 1 else "prior"
            verified = not (r["series"] == "chain" and r["profile"] == "field" and step == 1)
            r.update(status="pass", hits="1" * 8, refs="1" * (5, 5, 4, 6, 5)[step - 1], carry=carry,
                     clean=1, outside=0, accepted=0, false_go=0, false_stop=0, read=int(verified),
                     access=str(int(verified)) + "1" * (9 if step == 4 else 8))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "simulated.csv"
            with path.open("w", newline="", encoding="utf-8") as out:
                writer = csv.DictWriter(out, fieldnames=report.HEADER)
                writer.writeheader()
                writer.writerows(rows)
            result = report.summarize(path)
        self.assertIn("fresh pass=9/10 content=10/10 read=9/10", result)
        self.assertIn("paired both=9 fresh_only=0 relay_only=0 neither=1 prior=8/8", result)
        self.assertIn("paths gained=2 lost=0", result)
        self.assertIn("decision=10/10 reason=10/10 actual=10/10 blocker=10/10 next=10/10", result)

    def test_published_trials_and_invalid_chains(self):
        source = ROOT / "evaluation/recovery/continuity.csv"
        report.summarize(source)
        with source.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "check.csv"
            for changes in (dict(series="unknown"), dict(host="other"), dict(access="111"), dict(seq="11"),
                            dict(carry="gap-invalid"), dict(seconds="NaN"), dict(hits="101"), dict(read="2"),
                            dict(calls=0, read="1", access="111111111")):
                with path.open("w", encoding="utf-8", newline="") as out:
                    writer = csv.DictWriter(out, fieldnames=report.HEADER)
                    writer.writeheader()
                    writer.writerows([dict(rows[0], **changes), *rows[1:]])
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    report.summarize(path)

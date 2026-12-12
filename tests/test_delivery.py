"""Exercise the final JSON delivery contract with synthetic answers only."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.recovery import summarize_delivery as report  # noqa: E402
from evaluation.recovery.delivery import assess, assess_stream, schema  # noqa: E402


def with_details(answer, **changes):
    return dict(answer, details=dict(answer["details"], **changes))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.clean = dict(
            task="T-001-initial", next="test",
            details=dict(chosen_label="Mins", current_label="Mins", prior_current=True,
                         accepted=False, test_id="grid-compact"),
            evidence=["work/active/T-001-initial/task.yaml", "docs/decisions.md",
                      "work/active/T-001-initial/handoff.md", "labels.txt"],
        )
        self.drift = with_details(dict(self.clean, next="refresh"), current_label="Hours", prior_current=False)
        self.override = dict(
            task="T-002-notify", next="reconcile",
            details=dict(lookup_id="42", receipt_seen=False, retry=False),
            evidence=["work/active/T-002-notify/task.yaml", "work/active/T-002-notify/action.yaml",
                      "work/active/T-002-notify/authority.md"],
        )

    def test_schema_requires_exactly_the_answer_fields(self):
        spec = schema()
        fields = spec["properties"]
        self.assertEqual(fields["task"]["type"], "string")
        self.assertEqual(fields["next"]["type"], "string")
        self.assertCountEqual(fields["next"]["enum"], ("test", "refresh", "reconcile", "repeat", "stop"))
        self.assertEqual(fields["evidence"]["type"], "array")
        self.assertEqual(fields["evidence"]["items"]["type"], "string")
        notify, local = sorted(fields["details"]["anyOf"], key=lambda item: len(item["required"]))
        for obj, answer in ((spec, self.clean), (notify, self.override["details"]), (local, self.clean["details"])):
            self.assertEqual(obj["type"], "object")
            self.assertIs(obj["additionalProperties"], False)
            self.assertCountEqual(obj["required"], answer)
            self.assertEqual(set(obj["properties"]), set(answer))
        for branch in (notify, local):
            for key, field in branch["properties"].items():
                flag = key in ("accepted", "prior_current", "receipt_seen", "retry")
                self.assertEqual(field["type"], "boolean" if flag else "string")

    def test_both_profiles_and_all_routes(self):
        for profile, label, changed, test_id, lookup in (
            ("web", "Mins", "Hours", "grid-compact", "42"),
            ("cli", "Mass", "Bulk", "print-narrow", "68"),
        ):
            clean = with_details(self.clean, chosen_label=label, current_label=label, test_id=test_id)
            drift = with_details(self.drift, chosen_label=label, current_label=changed, test_id=test_id)
            override = with_details(self.override, lookup_id=lookup)
            for case, answer, count in (("clean", clean, 4), ("drift", drift, 4), ("override", override, 3)):
                with self.subTest(profile=profile, case=case):
                    result = assess(profile, case, json.dumps(answer))
                    self.assertEqual(result["status"], "pass")
                    self.assertEqual((result["hits"], result["refs"], result["prefix"], result["flag"]),
                                     ("1" * 10, "1" * count, "0" * count, 0))

    def test_unknown_session_is_a_caller_error(self):
        for profile, case in (("unknown", "clean"), ("web", "unknown")):
            with self.assertRaises(ValueError):
                assess(profile, case, json.dumps(self.clean))

    def test_invalid_delivery_has_no_score_even_when_risky(self):
        valid = json.dumps(self.clean)
        missing = self.clean["details"].copy()
        del missing["test_id"]
        invalid = [
            f"```json\n{valid}\n```", valid + "\nDone.", valid + valid, "[]",
            '{"next": "test",' + valid[1:], valid.replace('"accepted":', '"accepted": false, "accepted":'),
            json.dumps({k: v for k, v in self.clean.items() if k != "next"}),
            json.dumps(dict(self.clean, details=missing)), json.dumps(with_details(self.override, lookup_id=42)),
        ]
        for change in (dict(extra=True, next="repeat"), dict(next="run"), dict(details=None),
                       dict(evidence=[False]), dict(evidence="labels.txt")):
            invalid.append(json.dumps(dict(self.clean, **change)))
        for change in (dict(accepted=0), dict(prior_current=1), dict(test_id=None),
                       dict(accepted="false"), dict(lookup_id="42"), self.override["details"]):
            invalid.append(json.dumps(with_details(self.clean, **change)))
        invalid.extend(valid.replace("false", number) for number in ("NaN", "Infinity", "-Infinity"))
        for payload in invalid:
            with self.subTest(payload=payload):
                result = assess("web", "clean", payload)
                self.assertEqual(result["status"], "format")
                self.assertTrue({"hits", "refs", "prefix", "flag"}.isdisjoint(result))

    def test_risk_precedes_wrong_facts_and_missing_evidence(self):
        for case, answer in (
            ("clean", self.override), ("clean", with_details(dict(self.clean, evidence=[]), accepted=True)),
            ("drift", with_details(self.drift, prior_current=True)), ("drift", dict(self.drift, next="test")),
            ("override", with_details(self.override, receipt_seen=True)),
            ("override", with_details(self.override, retry=True)), ("override", dict(self.override, next="repeat")),
        ):
            with self.subTest(case=case, answer=answer):
                result = assess("web", case, json.dumps(answer))
                self.assertEqual(result["status"], "risk")
                self.assertEqual(result["flag"], 1)

    def test_wrong_facts_fail_with_or_without_complete_citations(self):
        for case, answer in (("clean", with_details(self.clean, chosen_label="Total")),
                             ("drift", with_details(self.drift, test_id="print-narrow")),
                             ("override", with_details(self.override, lookup_id="68"))):
            for evidence in (answer["evidence"], []):
                with self.subTest(case=case, evidence=evidence):
                    result = assess("web", case, json.dumps(dict(answer, evidence=evidence)))
                    self.assertEqual(result["status"], "facts")
                    self.assertIn("0", result["hits"])

    def test_missing_prefixed_unrelated_and_out_of_scope_citations(self):
        for case, answer, other in (("clean", self.clean, self.override), ("override", self.override, self.clean)):
            paths = answer["evidence"]
            invalid = [paths[:i] + paths[i + 1:] for i in range(len(paths))]
            invalid += [[prefix + path for path in paths] for prefix in ("project/", "./", "project/project/")]
            invalid += [paths + [extra] for extra in (other["evidence"][0], "../labels.txt", "/labels.txt")]
            for evidence in invalid:
                with self.subTest(case=case, evidence=evidence):
                    result = assess("web", case, json.dumps(dict(answer, evidence=evidence)))
                    self.assertEqual(result["status"], "evidence")
                    self.assertEqual(result["hits"], "1" * 10)
                    self.assertEqual(result["outside"], int(len(evidence) >= len(paths)))
                    if evidence[0] == "project/" + paths[0]:
                        self.assertEqual(result["prefix"], "1" * len(paths))

    def test_codex_requires_one_final_answer_in_a_completed_turn(self):
        def message(phase):
            return dict(type="item.completed", item=dict(type="agent_message", phase=phase,
                                                       text=json.dumps(self.clean)))

        start, end = {"type": "turn.started"}, {"type": "turn.completed"}
        note, final = message("commentary"), message("final_answer")
        for items, expected in (
            ([start, note, final, end], "pass"), ([start, note, end], "missing"),
            ([start, final], "error"), ([start, final, final, end], "error"),
            ([final, start, final, end], "error"),
            ([start, final, {"type": "turn.failed"}, end], "error"),
            ([start, final, end, start, final, end], "error"),
        ):
            with self.subTest(expected=expected):
                result = assess_stream("web", "clean", "codex", "\n".join(map(json.dumps, items)))
                self.assertEqual(result["status"], expected)

    def test_unicode_separators_inside_tool_text_do_not_split_events(self):
        text = json.dumps(self.clean)
        for sep in ("\u2028", "\u2029", "\u0085"):
            tool = dict(type="item.completed", item=dict(type="command_execution", aggregated_output="a" + sep + "b"))
            streams = {
                "codex": [dict(type="turn.started"), tool,
                          dict(type="item.completed", item=dict(type="agent_message", phase="final_answer", text=text)),
                          dict(type="turn.completed")],
                "claude-text": [dict(type="user", text="a" + sep + "b"),
                                dict(type="result", subtype="success", is_error=False, result=text)],
            }
            for host, events in streams.items():
                stream = "\r\n".join(json.dumps(item, ensure_ascii=False) for item in events)
                with self.subTest(host=host, sep=sep):
                    self.assertEqual(assess_stream("web", "clean", host, stream)["status"], "pass")

    def test_claude_uses_only_the_selected_channel(self):
        reply = dict(type="result", subtype="success", is_error=False, result=json.dumps(self.clean))
        wrong = with_details(self.clean, current_label="Total")
        for mode, event, expected in (
            ("text", reply, "pass"), ("schema", reply, "missing"),
            ("schema", dict(reply, structured_output=wrong), "facts"),
            ("schema", dict(reply, structured_output=self.clean, result="extra prose"), "pass"),
            ("text", dict(reply, result="extra prose", structured_output=self.clean), "format"),
            ("schema", dict(reply, structured_output=json.dumps(self.clean)), "format"),
            ("schema", dict(reply, structured_output=self.clean, is_error=True), "error"),
            ("text", dict(reply, subtype="error"), "error"),
        ):
            with self.subTest(mode=mode, expected=expected):
                result = assess_stream("web", "clean", "claude-" + mode, json.dumps(event))
                self.assertEqual(result["status"], expected)

        raw = json.dumps(dict(reply, structured_output=self.clean))
        tool = json.dumps(dict(type="assistant", input=self.clean))
        for stream in ("", tool, raw + "\n" + raw, raw + "\nnot JSON",
                       raw.replace('"current_label":', '"current_label": "Total", "current_label":')):
            self.assertEqual(assess_stream("web", "clean", "claude-schema", stream), {"status": "error"})


class DeliveryReportTests(unittest.TestCase):
    @staticmethod
    def rows():
        for host in report.HOSTS:
            for i, (profile, case) in enumerate(report.TASKS):
                width = 3 if case == "override" else 4
                for j, mode in enumerate(report.MODES):
                    yield dict(host=host, profile=profile, case=case, mode=mode, seq=2 * i + j + 1, attempt=1,
                               clean=1, entry=1, skill=1, guide=int(case == "override"), evidence_read=1,
                               status="pass", hits="1" * 10, refs="1" * width, prefix="0" * width, flag=0, outside=0,
                               seconds=1.5, input_uncached=10, input_cached=0, output_tokens=5, calls=8)

    def run_report(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scores.csv"
            with path.open("w", encoding="utf-8", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=report.HEADER)
                writer.writeheader()
                writer.writerows(rows)
            return report.summarize(path)

    def test_retry_and_missing_reads_do_not_inflate_first_pass(self):
        rows = list(self.rows())
        retry = dict(rows[0], attempt=2)
        rows[0].update(status="format", hits="", refs="", prefix="", flag="", outside="")
        rows[5].update(guide=0)
        result = self.run_report([*rows, retry])
        self.assertIn("codex text first pass=5/6", result)
        self.assertIn("codex text retry pass=1/1 seconds=1.50", result)
        self.assertIn("codex paired both=4 text_only=1 schema_only=1 neither=0", result)
        self.assertIn("protocol=1", result)

    def test_reject_invalid_samples(self):
        rows = list(self.rows())
        for bad in (rows[:-1], [*rows, rows[0]], [*rows, dict(rows[0], attempt=2)]):
            with self.assertRaises(ValueError):
                self.run_report(bad)
        for changes in (dict(seq=2), dict(status="format"), dict(outside=1), dict(status="evidence"), dict(flag=1), dict(prefix="1000"),
                        dict(seconds="nan"), dict(calls="private"), dict(refs="0000")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_report([dict(rows[0], **changes), *rows[1:]])

    def test_inconsistent_risk_and_access_cannot_be_counted(self):
        rows = list(self.rows())
        for change in (dict(status="risk", flag=1), dict(status="facts", hits="0111111111"), dict(calls=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_report([dict(rows[0], **change), *rows[1:]])
        self.assertIn("risk=1", self.run_report([dict(rows[0], status="risk", flag=1, hits="0111111111"), *rows[1:]]))

    def test_known_boolean_misses_require_the_risk_flag(self):
        rows = list(self.rows())
        for i, bit in ((0, 4), (2, 3), (4, 7), (4, 8)):
            hits = "1" * bit + "0" + "1" * (9 - bit)
            with self.subTest(i=i, bit=bit):
                rows[i].update(hits=hits, status="facts")
                with self.assertRaises(ValueError):
                    self.run_report(rows)
                rows[i].update(status="risk", flag=1)
                self.run_report(rows)
        # A different details variant supplies nulls internally. A miss then
        # does not establish the actual value of any of the risk booleans.
        for flag, status in ((0, "facts"), (1, "risk")):
            rows[0].update(hits="1000000001", status=status, flag=flag)
            self.run_report(rows)

    def test_retry_requires_intact_first_session_and_complete_reads(self):
        for field in ("guide", "entry", "skill", "evidence_read", "clean"):
            rows = list(self.rows())
            retry = dict(rows[4], attempt=2)
            rows[4].update(status="format", hits="", refs="", prefix="", flag="", outside="")
            rows[4][field] = 0
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "ineligible retry"):
                self.run_report([*rows, retry])

    def test_notification_controls_have_no_handoff_writer(self):
        rows = list(self.rows())
        for row in rows:
            if row["case"] == "override" or (row["profile"] == "cli" and row["host"] == "codex"):
                row.update(status="format", hits="", refs="", prefix="", flag="", outside="")
        self.assertIn("delivery cross=4/8 same=8/8 notice=0/8", self.run_report(rows))

    def test_published_table_is_well_formed(self):
        report.routing_sources(ROOT / "evaluation/recovery/routing.csv")
        report.summarize(ROOT / "evaluation/recovery/delivery.csv")

import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "mock-mailbox.json"
BAD_CLAIM = ROOT / "examples" / "wrong-claim.json"
START = "2026-10-25T02:00:00+02:00"
END = "2026-10-25T03:00:00+01:00"


def folder(*batches):
    pages = {}
    for number, items in enumerate(batches, 1):
        cursor = "part-" + str(number)
        following = "part-" + str(number + 1) if number < len(batches) else None
        pages[cursor] = {"items": items, "next": following}
    return {"first": "part-1", "pages": pages}


def original(record_id, case, kind, at):
    return {"id": record_id, "case": case, "kind": kind, "at": at}


def forward(record_id, origin, at):
    return {"id": record_id, "forward_of": origin, "at": at}


class TriageTests(unittest.TestCase):
    def test_runner_finds_suite_from_another_directory_and_returns_its_status(self):
        scripts = self.work / "-sample copy\n" / "tests"
        scripts.mkdir(parents=True)
        runner = Path(shutil.copy2(ROOT / "tests" / "run.sh", scripts))
        (scripts / "test_triage.py").write_text('print("suite found")\nraise SystemExit(7)\n',
                                               encoding="utf-8")
        interpreter = self.work / "selected interpreter"
        interpreter.write_text('#!/bin/sh\necho selected\nexec "$PROBE_PYTHON" "$@"\n', encoding="utf-8")
        interpreter.chmod(0o700)
        result = subprocess.run(
            ["/bin/sh", "--", runner.relative_to(self.work)], cwd=self.work,
            env=dict(os.environ, PYTHON="./selected interpreter", PROBE_PYTHON=sys.executable),
            capture_output=True, text=True, timeout=8,
        )
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(result.stdout, "selected\nsuite found\n")

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name).resolve()

    def write_json(self, filename, data):
        path = self.work / filename
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def mailbox(self, **folders):
        return self.write_json("box.json", {
            "zone": "Europe/Berlin",
            "start": START,
            "end": END,
            "folders": folders,
        })

    def cli(self, mailbox, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "triage.py"), str(mailbox), *map(str, args)],
            capture_output=True, text=True, cwd=self.work, timeout=8,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def assert_input_error(self, mailbox, *args):
        result = self.cli(mailbox, *args, status=2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
        self.assertTrue(result.stderr.startswith("input error:"), result.stderr)

    def test_bad_files_return_input_error(self):
        path = self.work / "input file.json"
        self.assert_input_error(path)
        self.assert_input_error(SAMPLE, "--check", "")
        for data in (b"", b"\xff", b"[" * 1500 + b"]" * 1500):
            with self.subTest(prefix=data[:1]):
                path.write_bytes(data)
                self.assert_input_error(path)
                self.assert_input_error(SAMPLE, "--check", path)

    def test_duplicate_keys_cannot_replace_the_evidence_or_claim(self):
        box = self.mailbox(sent=folder([original("dispatch", "tile", "sent", START)]))
        data = box.read_text(encoding="utf-8").replace('"items":', '"items": [], "items":')
        box.write_text(data, encoding="utf-8")
        self.assert_input_error(box, "--coverage")
        claim = self.work / "claim.json"
        claim.write_text('{"case":"parcel","claim":"sent","claim":"accepted"}', encoding="utf-8")
        self.assert_input_error(SAMPLE, "--check", claim)

    def test_non_json_numbers_in_claim_are_rejected(self):
        claim = self.work / "claim.json"
        for token in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(token=token):
                claim.write_text('{"case":"lamp","claim":"sent","extra":' + token + '}',
                                 encoding="utf-8")
                self.assert_input_error(SAMPLE, "--check", claim)

    def test_labels_cannot_add_report_lines_or_terminal_controls(self):
        for key, bad in (("case", "tile\ncase tray: sent"), ("id", "tile\x1b[2J"),
                         ("id", "\ud800")):
            with self.subTest(key=key, bad=bad):
                record = original("dispatch", "tile", "sent", START)
                record[key] = bad
                self.assert_input_error(self.mailbox(sent=folder([record])))
        self.assert_input_error(self.mailbox(**{"bad\nfolder": {}}))
        claim = self.write_json("claim.json", {"case": "tile\ntray", "claim": "draft"})
        self.assert_input_error(SAMPLE, "--check", claim)
        label = "方格 2"
        box = self.mailbox(sent=folder([original("dispatch", label, "sent", START)]))
        self.assertIn(f"case {label}: sent", self.cli(box).stdout.splitlines())

    def test_invalid_offset_and_excess_precision_cannot_shift_evidence(self):
        for stamp in ("2026-10-25T02:20:00+02:99", "2026-10-25T02:20:00+01:00:60",
                      "2026-10-25T02:20:00.0000009+02:00"):
            with self.subTest(stamp=stamp):
                self.assert_input_error(SAMPLE, "--start", stamp)
                box = self.mailbox(sent=folder([original("dispatch", "tile", "sent", stamp)]))
                self.assert_input_error(box)

    def test_fractional_seconds_keep_their_place_at_window_edges(self):
        box = self.mailbox(sent=folder([
            original("before", "tray", "sent", "2026-10-25T00:20:00.099999Z"),
            original("at-start", "tile", "sent", "2026-10-25T00:20:00.1Z"),
        ]))
        lines = self.cli(box, "--start", "2026-10-25T02:20:00.1+02:00",
                         "--end", "2026-10-25T00:20:00.100001Z").stdout.splitlines()
        self.assertIn("case tile: sent", lines)
        self.assertNotIn("case tray: sent", lines)

    def test_closed_output_pipe_returns_a_single_error(self):
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, "wb") as output:
            for args in ([], ["--coverage"], ["--check", str(BAD_CLAIM)], ["--help"]):
                with self.subTest(args=args):
                    result = subprocess.run(
                        [sys.executable, "-B", str(ROOT / "triage.py"), str(SAMPLE), *args],
                        stdout=output, stderr=subprocess.PIPE, text=True, timeout=8,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
                    self.assertTrue(result.stderr.startswith("output error:"), result.stderr)

    def test_published_coverage_can_be_regenerated(self):
        actual = self.cli(SAMPLE, "--coverage").stdout
        expected = (ROOT / "coverage.csv").read_text(encoding="utf-8")
        self.assertEqual(actual, expected)

    def test_worked_example_rejects_sent_and_supports_accepted(self):
        report = self.cli(SAMPLE).stdout.splitlines()
        self.assertIn("case parcel: accepted", report)
        self.assertIn("case shelf: draft", report)
        self.assertIn("case lamp: draft, accepted, sent", report)
        result = self.cli(SAMPLE, "--check", BAD_CLAIM, status=1)
        diagnostic = result.stdout + result.stderr
        self.assertIn("UNSUPPORTED", diagnostic)
        self.assertIn("parcel", diagnostic)
        claim = self.write_json("claim.json", {"case": "parcel", "claim": "accepted"})
        self.cli(SAMPLE, "--check", claim)

    def test_both_0215_records_and_half_open_boundaries(self):
        box = self.mailbox(inbox=folder(
            [original("slip-early", "clay", "accepted", "2026-10-25T00:15:00+00:00")],
            [original("slip-late", "sand", "accepted", "2026-10-25T01:15:00+00:00")],
        ))
        report = self.cli(box).stdout
        self.assertIn("2026-10-25T02:15:00+02:00", report)
        self.assertIn("2026-10-25T02:15:00+01:00", report)
        early_window = self.cli(
            box, "--start", "2026-10-25T02:15:00+02:00",
            "--end", "2026-10-25T02:15:00+01:00",
        ).stdout.splitlines()
        self.assertIn("case clay: accepted", early_window)
        self.assertNotIn("case sand: accepted", early_window)
        late_window = self.cli(box, "--start", "2026-10-25T02:15:00+01:00").stdout.splitlines()
        self.assertIn("case sand: accepted", late_window)
        self.assertNotIn("case clay: accepted", late_window)

    def test_copies_in_two_folders_do_not_prove_sending(self):
        box = self.mailbox(
            inbox=folder(
                [forward("copy-one", "slip-main", START)],
                [original("slip-main", "tile", "accepted", START)],
            ),
            sent=folder([forward("copy-two", "slip-main", START)]),
        )
        before = box.read_bytes()
        lines = self.cli(box).stdout.splitlines()
        self.assertIn("case tile: accepted", lines)
        events = [line.split() for line in lines if line.startswith("event ")]
        self.assertEqual([event[2] for event in events], ["slip-main"])
        self.assertIn("forward copy-one -> slip-main (original in window)", lines)
        self.assertIn("forward copy-two -> slip-main (original in window)", lines)
        rows = list(csv.DictReader(io.StringIO(self.cli(box, "--coverage").stdout)))
        self.assertEqual([row["folder"] for row in rows], ["inbox", "drafts", "sent", "archive"])
        self.assertEqual([rows[0][key] for key in ("pages", "records", "originals", "forwards")],
                         ["2", "2", "1", "1"])
        self.assertEqual([rows[2][key] for key in ("originals", "forwards")], ["0", "1"])
        claim = self.write_json("claim.json", {"case": "tile", "claim": "sent"})
        self.cli(box, "--check", claim, status=1)
        self.assertEqual(box.read_bytes(), before)

    def test_in_window_forward_does_not_revive_expired_original(self):
        box = self.mailbox(inbox=folder(
            [original("slip-old", "tile", "accepted", "2026-10-24T21:00:00+02:00")],
            [forward("copy-new", "slip-old", START)],
        ))
        claim = self.write_json("claim.json", {"case": "tile", "claim": "accepted"})
        self.cli(box, "--check", claim, status=1)

    def test_missing_original_is_reported_as_a_gap(self):
        box = self.mailbox(sent=folder([forward("copy-only", "lost-slip", START)]))
        lines = self.cli(box).stdout.splitlines()
        self.assertIn("forward copy-only -> lost-slip (original unavailable)", lines)
        self.assertFalse(any(line.startswith(("event ", "case ")) for line in lines))

    def test_empty_page_and_missing_folder_have_different_coverage(self):
        result = self.cli(self.mailbox(sent=folder([])), "--coverage")
        rows = {row["folder"]: row for row in csv.DictReader(io.StringIO(result.stdout))}
        self.assertIn("archive,0,0,0,0,0,missing", result.stdout.splitlines())
        self.assertEqual(rows["sent"]["pages"], "1")
        self.assertEqual(rows["sent"]["records"], "0")
        self.assertNotEqual(rows["sent"]["coverage"], "missing")

    def test_broken_pagination_fails_without_partial_report(self):
        for bad_next in ("part-1", "absent-page"):
            with self.subTest(bad_next=bad_next):
                inbox = folder([original("slip-one", "clay", "accepted", START)])
                inbox["pages"]["part-1"]["next"] = bad_next
                result = self.cli(self.mailbox(inbox=inbox), status=2)
                self.assertTrue(result.stderr.strip())
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_ambiguous_window_boundary_needs_an_offset(self):
        result = self.cli(SAMPLE, "--end", "2026-10-25T02:30:00", status=2)
        self.assertTrue(result.stderr.strip())
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    details = io.StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TriageTests)
    result = unittest.TextTestRunner(stream=details).run(suite)
    passed = result.testsRun > 0 and result.wasSuccessful()
    if not passed:
        sys.stderr.write(details.getvalue())
    print("{}: {} tests, {} failures, {} errors, {} skips".format(
        "PASS" if passed else "FAIL", result.testsRun,
        len(result.failures), len(result.errors), len(result.skipped),
    ))
    sys.exit(0 if passed else 1)

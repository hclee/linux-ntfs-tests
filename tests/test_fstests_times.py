#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Focused tests for xfstests runtime comparison and Actions reporting."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures" / "fstests-times"


def run_result(case, **environment):
    env = os.environ.copy()
    env.update(environment)
    return subprocess.run(
        [sys.executable, str(HERE / "fstests_result.py"),
         str(FIXTURES / "result.xml"), "ntfs_4k", "0",
         str(FIXTURES / "expected.txt"), f"generic/{case}"],
        env=env, text=True, capture_output=True, check=True).stdout


class ResultTests(unittest.TestCase):
    def test_within_budget_passes(self):
        output = run_result("within")
        self.assertIn("PASS: generic/within", output)
        self.assertNotIn("WARN:", output)
        self.assertNotIn("FAIL:", output)

    def test_warning_still_passes(self):
        output = run_result("warning")
        self.assertIn("WARN: generic/warning", output)
        self.assertIn("PASS: generic/warning", output)
        self.assertNotIn("FAIL: generic/warning", output)

    def test_failure_threshold_fails(self):
        output = run_result("failing")
        self.assertIn("WARN: generic/failing", output)
        self.assertIn("FAIL: generic/failing", output)

    def test_fast_case_is_skipped(self):
        output = run_result("fast")
        self.assertIn("timing check skipped", output)
        self.assertNotIn("WARN:", output)
        self.assertNotIn("FAIL:", output)

    def test_non_finite_time_fails(self):
        output = run_result("invalid")
        self.assertIn("FAIL: generic/invalid", output)
        self.assertIn("invalid xunit time", output)

    def test_stale_tag_warns_without_case_failure(self):
        output = run_result(
            "within", FSTESTS_TIME_CURRENT_TAG="ntfs-for-7.5-rc1")
        self.assertIn("WARN: fstests timing reference", output)
        self.assertIn("PASS: generic/within", output)


class ReportTests(unittest.TestCase):
    def test_reports_consistent_change_from_multiple_runs(self):
        output = subprocess.run(
            [sys.executable, str(HERE / "fstests_times.py"), "report",
             "--expected", str(FIXTURES / "expected.txt"),
             "--input", "111=" + str(FIXTURES / "run-a"),
             "--input", "222=" + str(FIXTURES / "run-b")],
            text=True, capture_output=True, check=True).stdout
        self.assertIn("generic/change 10 21.5 +11.5 +115.0% 2 111,222", output)
        self.assertNotIn("generic/within", output)


class SummaryTests(unittest.TestCase):
    def test_markdown_summary_and_warning_annotation(self):
        command = [sys.executable, str(HERE / "fstests_summary.py"),
                   str(FIXTURES / "expected.txt"),
                   str(FIXTURES / "summary.log")]
        summary = subprocess.run(
            command, text=True, capture_output=True, check=True).stdout
        self.assertIn("### xfstests timing warnings", summary)
        self.assertIn("`generic/075` `ntfs_4k`", summary)
        self.assertIn("12s, 10s", summary)
        self.assertNotIn("generic/538", summary)
        annotation = subprocess.run(
            [sys.executable, str(HERE / "fstests_summary.py"), "--annotations",
             str(FIXTURES / "expected.txt"),
             str(FIXTURES / "summary.log")],
            text=True, capture_output=True, check=True).stdout
        self.assertIn("::warning title=xfstests runtime::", annotation)
        self.assertIn("generic/075 ntfs_4k", annotation)


if __name__ == "__main__":
    unittest.main()

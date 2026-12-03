#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Print the result of selected xfstests cases from one xunit report.

    fstests_result.py REPORT SECTION ALLOW_NOTRUN BUDGETS TEST...

BUDGETS is a "case expected-seconds" file.  An empty or missing file disables
time checks; cases absent from the file are not checked.
"""
import math
import os
import sys
import xml.etree.ElementTree as ET

if len(sys.argv) < 6 or sys.argv[1] in ("-h", "--help"):
    print(__doc__.strip())
    sys.exit(0 if len(sys.argv) == 2 else 2)

path, section = sys.argv[1:3]
allow_notrun = sys.argv[3] == "1"
budget_path = sys.argv[4]
tests = sys.argv[5:]

budgets = {}
reference_tag = ""
if budget_path:
    try:
        with open(budget_path) as f:
            for number, line in enumerate(f, 1):
                if line.startswith("# reference-tag: "):
                    reference_tag = line.split(":", 1)[1].strip()
                fields = line.split("#", 1)[0].split()
                if not fields:
                    continue
                if len(fields) != 2:
                    print(f"FAIL: fstests timing budgets: {budget_path}:{number}: invalid entry")
                    continue
                try:
                    value = float(fields[1])
                except ValueError:
                    value = math.nan
                if not math.isfinite(value) or value < 0:
                    print(f"FAIL: fstests timing budgets: {budget_path}:{number}: invalid budget")
                    continue
                budgets[fields[0]] = value
    except OSError:
        pass

current_tag = os.environ.get("FSTESTS_TIME_CURRENT_TAG", "")
if reference_tag and current_tag and reference_tag != current_tag:
    print(f"WARN: fstests timing reference: expected from {reference_tag}, "
          f"newest tag is {current_tag}; timing checks still use the file")

try:
    warn_pct = float(os.environ.get("FSTESTS_TIME_WARN_PCT", "50"))
    fail_pct = float(os.environ.get("FSTESTS_TIME_FAIL_PCT", "100"))
    floor = float(os.environ.get("FSTESTS_TIME_FLOOR", "5"))
except ValueError:
    warn_pct = fail_pct = floor = math.nan
if (not math.isfinite(warn_pct) or not math.isfinite(fail_pct) or
    not math.isfinite(floor) or warn_pct < 0 or
    fail_pct < warn_pct or floor < 0):
    print("FAIL: fstests timing configuration: expected finite "
          "non-negative percentages with FSTESTS_TIME_WARN_PCT <= "
          "FSTESTS_TIME_FAIL_PCT, and non-negative FSTESTS_TIME_FLOOR")
    warn_pct = fail_pct = floor = math.nan

try:
    cases = {c.get("name"): c for c in ET.parse(path).getroot().iter("testcase")}
except (OSError, ET.ParseError) as e:
    cases = {}
    print(f"FAIL: fstests {section}: no report ({e})")

skipped = 0
for test in tests:
    case = cases.get(test)
    if case is None:
        print(f"FAIL: {test} {section}: did not run")
    elif case.find("skipped") is not None:
        skipped += 1
        status = "SKIP" if allow_notrun else "FAIL"
        message = case.find("skipped").get("message", "")
        print(f"{status}: {test} {section}: not run: {message}")
    elif case.find("failure") is not None or case.find("error") is not None:
        error = case.find("failure") if case.find("failure") is not None else case.find("error")
        print(f"FAIL: {test} {section}: {error.get('message', '')}")
    else:
        try:
            elapsed = float(case.get("time"))
        except (TypeError, ValueError):
            elapsed = math.nan
        expected = budgets.get(test)
        if not math.isfinite(elapsed):
            status, detail = "FAIL", "invalid xunit time"
        elif expected is not None and expected < floor:
            status = "PASS"
            detail = (f"took {elapsed:g}s (timing check skipped: expected "
                      f"{expected:g}s < floor {floor:g}s)")
        elif expected is not None:
            warn_limit = expected * (1 + warn_pct / 100)
            fail_limit = expected * (1 + fail_pct / 100)
            if elapsed >= warn_limit:
                increase = 100 * (elapsed / expected - 1) if expected else math.inf
                print(f"WARN: {test} {section}: took {elapsed:g}s > expected "
                      f"{expected:g}s (+{increase:g}%)")
            if elapsed >= fail_limit:
                status = "FAIL"
                detail = (f"runtime exceeded expected {expected:g}s by "
                          f"{fail_pct:g}% (limit {fail_limit:g}s)")
            else:
                status = "PASS"
                detail = (f"took {elapsed:g}s (expected {expected:g}s, "
                          f"warn {warn_limit:g}s, fail {fail_limit:g}s)")
        else:
            status, detail = "PASS", f"took {elapsed:g}s"
        print(f"{status}: {test} {section}: {detail}")
if allow_notrun and skipped == len(tests):
    print(f"FAIL: fstests {section}: all tests were skipped")

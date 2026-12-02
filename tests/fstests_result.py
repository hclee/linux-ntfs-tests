#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Print the result of selected xfstests cases from one xunit report.

    fstests_result.py REPORT SECTION ALLOW_NOTRUN BUDGETS TEST...

BUDGETS is a "case seconds" file.  An empty or missing file disables time
checks; cases absent from the file are not checked.
"""
import math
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
if budget_path:
    try:
        with open(budget_path) as f:
            for number, line in enumerate(f, 1):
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
        budget = budgets.get(test)
        if not math.isfinite(elapsed):
            status, detail = "FAIL", "invalid xunit time"
        elif budget is not None and elapsed > budget:
            status = "FAIL"
            detail = f"took {elapsed:g}s > budget {budget:g}s"
        else:
            status, detail = "PASS", f"took {elapsed:g}s"
        print(f"{status}: {test} {section}: {detail}")
if allow_notrun and skipped == len(tests):
    print(f"FAIL: fstests {section}: all tests were skipped")

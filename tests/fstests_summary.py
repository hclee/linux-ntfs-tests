#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render Actions annotations and a compact warning-only xfstests summary.

    fstests_summary.py EXPECTED SHELL_LOG
    fstests_summary.py --annotations EXPECTED SHELL_LOG

EXPECTED has "case seconds" lines. SHELL_LOG is the guest shell.log that
contains fstests_result.py's repeated PASS/WARN/FAIL lines. The default
output is empty unless a WARN verdict exists.
"""
from pathlib import Path
import re
import sys

PASS_RE = re.compile(
    r"^PASS: ([^ ]+) ([^:]+): took ([0-9.]+)s"
    r"(?:.*expected ([0-9.]+)s, warn ([0-9.]+)s, fail ([0-9.]+)s)?")
WARN_RE = re.compile(
    r"^WARN: ([^ ]+) ([^:]+): took ([0-9.]+)s > expected "
    r"([0-9.]+)s \(\+([0-9.]+)%\)")
FAIL_RE = re.compile(r"^FAIL: ([^ ]+) ([^:]+):")
SKIP_RE = re.compile(r"^SKIP: ([^ ]+) ([^:]+):")


def read_expected(path):
    expected = {}
    for line in open(path):
        fields = line.split("#", 1)[0].split()
        if len(fields) == 2:
            expected[fields[0]] = fields[1]
    return expected


def read_runs(path):
    runs = {}
    pending_warning = {}
    for line in Path(path).read_text(errors="replace").splitlines():
        match = WARN_RE.match(line)
        if match:
            case, section, elapsed, expected, pct = match.groups()
            pending_warning[(case, section)] = (elapsed, expected, pct)
            continue
        match = PASS_RE.match(line)
        if match:
            case, section, elapsed, expected, warning, failure = match.groups()
            warning_text = pending_warning.pop((case, section), None)
            status = "WARN" if warning_text else "PASS"
            runs.setdefault((case, section), []).append({
                "elapsed": elapsed, "status": status, "expected": expected,
                "warn": warning, "fail": failure,
                "increase": warning_text[2] if warning_text else None,
            })
            continue
        match = FAIL_RE.match(line)
        if match and match[1].startswith(("generic/", "shared/")):
            case, section = match.groups()
            previous = pending_warning.pop((case, section), None)
            runs.setdefault((case, section), []).append({
                "elapsed": previous[0] if previous else None,
                "status": "FAIL",
                "expected": previous[1] if previous else None,
                "warn": None, "fail": None,
                "increase": previous[2] if previous else None,
            })
            continue
        match = SKIP_RE.match(line)
        if match:
            case, section = match.groups()
            runs.setdefault((case, section), []).append({
                "elapsed": None, "status": "SKIP", "expected": None,
                "warn": None, "fail": None, "increase": None,
            })
    return runs


def annotations(runs):
    for (case, section), samples in runs.items():
        for sample in samples:
            if sample["status"] == "WARN":
                print(f"::warning title=xfstests runtime::{case} {section}: "
                      f"took {sample['elapsed']}s, expected "
                      f"{sample['expected']}s (+{sample['increase']}%)")


def warning_summary(expected_file, log):
    expected = read_expected(expected_file)
    runs = read_runs(log)
    warnings = []
    for (case, section), samples in sorted(runs.items()):
        if not case.startswith(("generic/", "shared/")):
            continue
        if any(s["status"] == "FAIL" for s in samples) or \
                not any(s["status"] == "WARN" for s in samples):
            continue
        measured = ", ".join(f"{s['elapsed']}s" for s in samples)
        increases = [s["increase"] for s in samples if s["increase"]]
        expected_text = expected.get(case)
        base = f"{expected_text}s expected" if expected_text else "expected"
        warnings.append(f"- `{case}` `{section}`: {measured}; {base}; "
                        f"warning +{', +'.join(increases)}%")
    if warnings:
        print("### xfstests timing warnings")
        print()
        print("\n".join(warnings))


def main():
    annotations_only = len(sys.argv) == 4 and sys.argv[1] == "--annotations"
    offset = 2 if annotations_only else 1
    if len(sys.argv) != offset + 2 or sys.argv[offset] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(sys.argv) == 2 else 2
    if annotations_only:
        annotations(read_runs(sys.argv[3]))
    else:
        warning_summary(sys.argv[1], sys.argv[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect xfstests timings from Actions runs and refresh/report comparisons.

    fstests_times.py newest [REPOSITORY]
    fstests_times.py report --expected FILE --runs ID... [--runs ID ...]
    fstests_times.py refresh --expected FILE --tag TAG --runs ID...

For offline tests or pre-downloaded artifacts, use --input ID=DIRECTORY in
place of --runs.  Actions artifacts are cached below .fstests-times-cache.
"""
import argparse
from collections import defaultdict
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET

NTFS_REPO = "https://git.kernel.org/pub/scm/linux/kernel/git/linkinjeon/ntfs.git"
TAG_RE = re.compile(r"^ntfs-for-([0-9]+(?:\.[0-9]+)+)-rc([0-9]+)$")
TIMING_RE = re.compile(
    r"^(PASS|WARN): ((?:generic/[^ ]+)|(?:shared/[^ ]+)) ([^:]+): took "
    r"([0-9]+(?:\.[0-9]+)?)s")


def newest_tag(repo):
    refs = subprocess.check_output(
        ["git", "ls-remote", "--tags", repo, "refs/tags/ntfs-for-*-rc*"],
        text=True)
    found = []
    for line in refs.splitlines():
        ref = line.split()[1].removeprefix("refs/tags/")
        if ref.endswith("^{}"):
            continue
        match = TAG_RE.fullmatch(ref)
        if match:
            found.append((tuple(map(int, match[1].split("."))),
                          int(match[2]), ref))
    if not found:
        raise ValueError("no ntfs-for-<version>-rc<N> tags found")
    return max(found)[2]


def read_expected(path):
    expected = {}
    tag = ""
    for line in open(path):
        if line.startswith("# reference-tag: "):
            tag = line.split(":", 1)[1].strip()
        fields = line.split("#", 1)[0].split()
        if len(fields) == 2:
            expected[fields[0]] = float(fields[1])
    return tag, expected


def parse_xml(path, include_failed):
    samples = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        try:
            elapsed = float(case.get("time"))
        except (TypeError, ValueError):
            continue
        if (math.isfinite(elapsed) and case.find("skipped") is None and
            (include_failed or case.find("failure") is None and
             case.find("error") is None)):
            samples.setdefault(case.get("name"), []).append(elapsed)
    return samples


def parse_logs(directory, include_failed=True):
    samples = defaultdict(list)
    previous = None
    for path in sorted(Path(directory).rglob("shell.log")):
        for line in path.read_text(errors="replace").splitlines():
            match = TIMING_RE.match(line)
            if not match:
                previous = None
                continue
            item = (match[2], float(match[4]), match[3])
            if match[1] == "PASS" and previous == item:
                continue
            samples[match[2]].append(item[1])
            previous = item
    for path in sorted(Path(directory).rglob("result.xml")):
        for case, values in parse_xml(path, include_failed).items():
            if case not in samples:
                samples[case].extend(values)
    return dict(samples)


def inputs(args):
    result = []
    for item in args.input or []:
        run, directory = item.split("=", 1)
        result.append((run, Path(directory)))
    cache = Path(args.cache)
    for run in args.runs or []:
        directory = cache / run
        if not directory.exists() or not any(directory.rglob("shell.log")):
            directory.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["gh", "run", "download", run, "-R", args.repo, "-D",
                 str(directory)],
                check=True)
        result.append((run, directory))
    if not result:
        raise ValueError("give at least one --runs or --input")
    return result


def report(args):
    _, expected = read_expected(args.expected)
    by_case = defaultdict(list)
    run_names = defaultdict(set)
    for run, directory in inputs(args):
        for case, values in parse_logs(directory).items():
            if case in expected:
                by_case[case].extend(values)
                run_names[case].add(run)
    changes = []
    for case, values in by_case.items():
        baseline = expected[case]
        measured = statistics.median(values)
        delta = measured - baseline
        pct = 100 * delta / baseline if baseline else math.inf
        threshold = max(args.floor, args.pct * baseline / 100)
        support = sum((value - baseline) >= threshold for value in values)
        if delta < 0:
            support = sum((baseline - value) >= threshold for value in values)
        if abs(delta) >= threshold and support >= args.repeat_count:
            changes.append((abs(pct), case, baseline, measured, delta, pct,
                            ",".join(sorted(run_names[case])), len(values)))
    print("# Meaningful change: median differs by max "
          f"{args.floor:g}s or {args.pct:g}%, with {args.repeat_count} "
          "samples agreeing")
    print("case expected_s measured_s delta_s delta_pct samples runs")
    for _, case, base, measured, delta, pct, runs, count in sorted(
            changes, reverse=True):
        print(f"{case} {base:g} {measured:g} {delta:+g} {pct:+.1f}% "
              f"{count} {runs}")
    return 0


def refresh(args):
    samples = defaultdict(list)
    run_ids = []
    for run, directory in inputs(args):
        run_ids.append(run)
        for case, values in parse_logs(directory, include_failed=False).items():
            samples[case].extend(values)
    if not samples:
        raise ValueError("no xfstests times found")
    lines = [
        "# Per-case expected xfstests runtime in seconds.",
        f"# reference-tag: {args.tag}",
        "# Source Actions runs: " + " ".join(run_ids),
        "# Per-case median of completed reference-tag samples (full + quick "
        "runs preferred).",
        "# Failed, skipped and otherwise incomplete cases are intentionally absent.",
    ]
    lines.extend(f"{case} {statistics.median(values):g}"
                 for case, values in sorted(samples.items()))
    Path(args.expected).write_text("\n".join(lines) + "\n")
    print(f"wrote {len(samples)} cases from {len(run_ids)} run(s) to "
          f"{args.expected}")
    return 0


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    newest = sub.add_parser("newest")
    newest.add_argument("repository", nargs="?", default=NTFS_REPO)
    for name in ("report", "refresh"):
        command = sub.add_parser(name)
        command.add_argument("--expected", required=True)
        command.add_argument("--runs", nargs="+", action="extend")
        command.add_argument("--input", action="append", metavar="ID=DIRECTORY")
        command.add_argument("--cache", default=".fstests-times-cache")
        command.add_argument("--repo", default="hclee/linux-ntfs-tests")
        if name == "report":
            command.add_argument("--pct", type=float, default=50)
            command.add_argument("--floor", type=float, default=10)
            command.add_argument("--repeat-count", type=int, default=2)
        else:
            command.add_argument("--tag")
    args = parser.parse_args()
    if args.command == "newest":
        print(newest_tag(args.repository))
        return 0
    if args.command == "report":
        return report(args)
    args.tag = args.tag or newest_tag(NTFS_REPO)
    return refresh(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ET.ParseError, subprocess.CalledProcessError,
            ValueError) as error:
        sys.exit(f"error: {error}")

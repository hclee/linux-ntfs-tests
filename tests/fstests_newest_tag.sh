#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Print the newest ntfs-for-<kernel-version>-rc<N> tag in REPOSITORY.
#   fstests_newest_tag.sh [REPOSITORY]
set -euo pipefail
case "${1:-}" in -h|--help) sed -n '3,/^set -euo/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0;; esac
repo=${1:-https://git.kernel.org/pub/scm/linux/kernel/git/linkinjeon/ntfs.git}
tag=$(git ls-remote --tags "$repo" 'refs/tags/ntfs-for-*-rc*' |
	awk '{sub("refs/tags/", "", $2); if ($2 ~ /\^\{\}$/) next;
		if ($2 ~ /^ntfs-for-[0-9]+(\.[0-9]+)+-rc[0-9]+$/) {
			tag=$2
			sub("^ntfs-for-", "", tag)
			split(tag, v, "-rc")
			print v[1], v[2], $2
		}}' |
	sort -V -k1,1 -k2,2 | tail -1 | awk '{print $3}')
[ -n "$tag" ] || { echo "no ntfs-for-<version>-rc<N> tags in $repo" >&2; exit 1; }
printf '%s\n' "$tag"

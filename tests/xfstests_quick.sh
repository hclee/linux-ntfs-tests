# SPDX-License-Identifier: GPL-2.0-or-later
# A quick xfstests regression set for proposed NTFS patch series, with each
# case run three times.  The FSTESTS_TESTS workflow input may replace this
# selection.
FSTESTS_TESTS=${FSTESTS_TESTS:-"
generic/075 generic/013 generic/344 generic/538
generic/816 generic/817 generic/818"}
FSTESTS_REPEAT=${FSTESTS_REPEAT:-3}
. "$HARNESS/xfstests_github.sh"

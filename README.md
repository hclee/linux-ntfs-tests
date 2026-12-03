# linux-ntfs tests

Tests for the Linux NTFS drivers: the read-write `fs/ntfs` driver
(linkinjeon/ntfs.git, branch `ntfs-next`) and `fs/ntfs3`. Each test boots a
kernel you built in QEMU, makes NTFS volumes, drives the driver into a known
bug and checks the data, the on-disk metadata (`ntfsck`) and the kernel log
(KASAN, lockdep, UBSAN).

Most tests are reproducers of driver bugs: they fail on a kernel without the
fix and pass with it. `tests/expected/ntfs-next.txt` lists what plain
ntfs-next is expected to give, and CI flags any test whose result changes.

## What you need

- x86-64 Linux with KVM access (`/dev/kvm`); root is not needed.
- QEMU (`qemu-system-x86_64`), gcc with a static libc (the VM's init program
  is linked statically), make, cpio, python3, zstd and xz.
- What a kernel build needs (bc, bison, flex, libelf, openssl headers);
  ccache is used when installed.
- ntfs-3g for `mkntfs` and the FUSE driver (several tests cross-check with
  it; Arch Linux ships `mkntfs` in its own `ntfsprogs` package), xfsprogs
  for `xfs_io` and attr for `setfattr`.
- ntfsprogs-plus (<https://github.com/ntfsprogs-plus/ntfsprogs-plus>) for
  `ntfsck` and `ntfsinfo`, in `PATH` or named by `NTFSCK` and `NTFSINFO`.
  The expected results were made with ntfs-3g's mkntfs; install
  ntfsprogs-plus under its own prefix if its mkntfs should not take over.
- An xfstests checkout with fsx built (`XFSTESTS=/path/to/xfstests`) for
  `fsx_parallel`, which fails without it (leave it out with
  `SKIP=fsx_parallel.sh`); `make configure && ./configure && make -C lib &&
  make -C ltp fsx` builds only fsx, as CI does. The crash suite also needs
  `src/log-writes/replay-log` from a full xfstests build.
- For `fstests_batch`: a full xfstests build (`FSTESTS=/path/to/xfstests`)
  of the commit in `fstests/base` with `git am fstests/patches/*.patch` on
  top (fstests tests not merged upstream yet, and FSTYP=ntfs support), and
  ntfsprogs-plus installed with its `mkfs.ntfs` and `fsck.ntfs` links.
  The VM also needs systemd-udevd and udevadm for device-mapper tests.

Debian or Ubuntu (Ubuntu 26.04 is tested in CI):

```bash
sudo apt install qemu-system-x86 gcc make libc6-dev cpio python3 zstd xz-utils \
    bc bison flex libelf-dev libssl-dev ccache perl kmod dwarves ntfs-3g xfsprogs \
    autoconf automake libtool pkg-config libblkid-dev uuid-dev libgnutls28-dev \
    libgcrypt20-dev git attr xfslibs-dev libacl1-dev
```

Arch Linux (tested in CI):

```bash
sudo pacman -S --needed qemu-base gcc make cpio python zstd xz bc bison flex libelf \
    openssl ccache perl kmod pahole ntfs-3g ntfsprogs xfsprogs autoconf automake libtool pkgconf \
    util-linux-libs gnutls libgcrypt git attr acl
```

ntfsprogs-plus from source:

```bash
git clone --depth 1 https://github.com/ntfsprogs-plus/ntfsprogs-plus.git
cd ntfsprogs-plus && ./autogen.sh && ./configure --prefix=/opt/ntfsprogs-plus && make && sudo make install
export NTFSCK=/opt/ntfsprogs-plus/sbin/ntfsck NTFSINFO=/opt/ntfsprogs-plus/bin/ntfsinfo
```

The guest mounts the host's root file system read-only over virtio-9p and
runs the host's own tools (PATH /usr/local/sbin, /usr/local/bin, /usr/bin,
/usr/sbin), so whatever is installed on the host is what the tests use.
`vm/build_kernel.sh` builds in a private mount namespace so ccache results
are shared between source trees; where unprivileged user namespaces are
blocked (Ubuntu 24.04: `kernel.apparmor_restrict_unprivileged_userns=1`) it
builds in place instead.

## Quick start

```bash
git clone --depth 1 --branch ntfs-next https://git.kernel.org/pub/scm/linux/kernel/git/linkinjeon/ntfs.git ../ntfs
vm/build_kernel.sh ../ntfs ../build-ntfs debug
tests/run_reproducers.sh ../build-ntfs /var/tmp/repro | tee /var/tmp/repro.txt
tests/compare_results.py tests/expected/ntfs-next.txt /var/tmp/repro.txt
```

One test:

```bash
tests/run_reproducers.sh ../build-ntfs /var/tmp/repro short_write_size.sh
```

Each test leaves `WORKDIR/<test>/shell.log` (the guest script under `bash
-x`) and `console.log` (the kernel log). `CLUSTERS="512 4096"` limits the
cluster sizes; `MEM`, `SMP` and `TIMEOUT` size the VM; `JOBS=4` runs four
VMs at once. Every script prints
its usage with `--help`.

## Layout

| Path | What |
|---|---|
| `vm/build_kernel.sh` | builds a kernel for the VM: virtio, 9p, loop and ntfs built in, ntfs3 as a module; `debug` adds KASAN, lockdep, UBSAN |
| `vm/run_vm.sh`, `vm/init.c`, `vm/vm_shell.py` | boot the kernel in QEMU and run a guest script as root |
| `vm/apply_patches.sh` | applies lore series (b4), mbox or diff files by URL, or local files to a kernel tree as commits |
| `vm/check_patches.sh` | per-commit gcc/clang W=1, sparse and checkpatch of a patch series, reporting only what each commit adds |
| `tests/run_reproducers.sh` | runs the reproducers and prints one line per test |
| `tests/run_guest_script.sh` | runs one guest script |
| `tests/run_kernel_tests.sh` | the Python suites for the online defragmentation ioctls (`SUITE=move`, `online`, `crash`) |
| `tests/*.sh` | the guest scripts (reproducers) |
| `tests/*.c` | C helpers, built by `make -C tests` |
| `tests/*.py` | helpers; `ntfsdefrag.py` is an independent NTFS parser and offline defragmenter the suites use to check images |
| `patches/` | proposed kernel fixes the tests were checked against, ready for `vm/apply_patches.sh` |

## Tests

| Test | Checks |
|---|---|
| aio_dio_partial | an O_DIRECT write into reserved clusters that fails part way (source unmapped), asynchronous and synchronous, leaves no old disk contents readable |
| delalloc_accounting | free space reported by statfs() while delayed allocations are pending, after truncate, unlink and remount |
| delalloc_alloc_failure | a cluster allocation that fails with ENOMEM keeps other files' delalloc reservations |
| delalloc_failed_write | a failed buffered write into a hole releases its reservation |
| delalloc_partial_fail | a failed unaligned write into a hole leaves at most its two zeroed edge clusters allocated, also with 1 KiB and 2 KiB clusters, and no old data |
| delalloc_st_blocks | st_blocks with delayed allocation matches what it is after writeback and remount |
| delalloc_zero_race | writes into holes racing with FIEMAP_FLAG_SYNC writeback never expose old disk contents |
| hole_fill_stale | direct I/O writes and write faults into holes never expose old disk contents |
| short_copy_stale | a buffered write whose copy stops inside a cluster leaves the rest of it zeroed |
| short_write_size | a write that runs out of space does not leave the file size past the bytes written |
| keep_size_short_write | a short write keeps space preallocated with FALLOC_FL_KEEP_SIZE |
| killed_short_write | a writer killed by SIGKILL during its copy (userfaultfd) leaves zeroes, not old data |
| killed_write_mmap | a killed writer on a file with data past its initialized size, with a shared mapping made meanwhile: neither old data nor the mapped page's data lost |
| stale_write_mapping | a buffered write whose delalloc mapping was allocated and its page reclaimed while its copy was blocked keeps a byte stored meanwhile through a shared mapping |
| stale_wb_race | writeback does not write through a mapping cached before collapse/insert range, punch hole or truncate |
| writeback_fragmented_cost | fsync time of a dirty file, contiguous versus 4000 extents (measurement, not pass/fail; not run by default) |
| ntfs_compressed_* | compressed files and directories: fragmented free space, directory operations, stage-by-stage cross-checks with ntfs-3g and ntfs3, reservations and error paths |
| sparse_cu_* | sparse files with unusual compression unit values, including crafted images |
| slab_cache_names | slab cache names stay unique with both NTFS drivers loaded |
| fsx_parallel | xfstests' fsx, 4 instances of 40000 operations in parallel on each cluster size, then ntfsck |
| xfstests_quick | a compact NTFS xfstests regression set for proposed patch series, each case run three times, with `FSTESTS_TESTS` selecting a different set |
| fstests_batch | the fstests in fstests/patches (generic/816 to 818) with FSTYP=ntfs, one section per cluster size 512, 4096 and 65536; one PASS or FAIL line per test and section, results in fstests-results/ |
| xfstests_github | the 199 distinct generic tests from the GitHub NTFS test list, on a 4 KiB cluster volume; unsupported tests are reported as SKIP |
| ntfs3_extent_records, ntfs3_readdir_large | fs/ntfs3: attribute lists and extents, large directories (need fs/ntfs3 built as configured by build_kernel.sh) |

The suites run by `tests/run_kernel_tests.sh` need a kernel with the fs/ntfs
online defragmentation series (`NTFS_IOC_MOVE_CLUSTERS`, `FS_IOC_GETFSMAP`);
`SUITE=online` also needs an `ntfsdefrag` build (`NTFSDEFRAG`, and
`NTFSDEFRAG_FI` for its fault-injection build).

## Testing a kernel or patches on GitHub

The `test-kernel` workflow builds any kernel, with any patches on top, and
runs the reproducers on it, with nothing installed locally. On the
repository's Actions tab pick test-kernel, then Run workflow, and fill in
what you need; every field has a working default (plain ntfs-next, every
reproducer, Ubuntu 24.04, debug kernel):

- repo and ref: a kernel git repository and a branch, tag or commit id in it;
- patches: applied in order, separated by spaces; each is a lore link or
  message id (b4 fetches the whole series), the URL of an mbox or diff file,
  or a path in this repository such as `patches/v8-zero-for-a-killed-writer.diff`;
- tests: reproducer names, `.sh` optional; empty runs the default reproducers,
  not `xfstests_github`;
- distro and flavour: Ubuntu 24.04, Ubuntu 26.04, Arch Linux or both (Arch
  and Ubuntu 24.04); debug, lockdep or fast kernel. Lockdep enables the
  locking and watchdog checks used by the reference VM without KASAN or UBSAN.

To run the larger xfstests selection, set `tests` to `xfstests_github` and
`flavour` to `lockdep`. It uses the same patched xfstests build and tools as
`fstests_batch`, and has a five-hour VM timeout and a six-hour job timeout.
Set the `xfstests_tests` workflow input to a space-separated list such as
`generic/001` to select individual cases. Skipped cases are listed in the
workflow summary; an entirely skipped or incomplete run fails. Locally,
`FSTESTS_TESTS=generic/001` selects a single case.
Set `tests` to `xfstests_quick` for the compact proposal-testing selection:
generic/075, generic/013, generic/344, generic/538 and the NTFS-specific
generic/816 through generic/818, each case run three times. The same
`xfstests_tests` workflow input can replace that default selection.
The xunit duration of each completed case is compared with
`tests/expected/xfstests-times.txt`. The file is the median measurement from
one or more full runs on the newest exact
`ntfs-for-<kernel-version>-rc<number>` tag (release variants such as `-part2`
do not match). The header names that tag and the source Actions runs. The
rolling file is deliberately used instead of per-tag files: only the latest
reference is authoritative, while stale files are easy to identify. The
workflow prints a WARN (without failing) when the header tag is no longer the
newest tag.

By default a case at least 50% over expected prints a WARN and still passes;
at least 75% over expected prints a WARN and FAIL, and therefore fails the
run. A threshold review using the full and three quick rc5 measurements plus
the patched runs 46867284247 and 47006587879 kept WARN at 50% and tightened
FAIL from 100% to 75%. The per-case
rc5 medians are 8 seconds for 075, 8 for 013 and 4 for 344. Normal same-content
samples reached +50% (075 at 12 seconds and 344 at 6 seconds), so lowering the
WARN percentage would warn on known normal runs. FAIL at 75% keeps a 25-point
margin over those normal samples while still detecting the older 26--30 second
075 and 28--29 second 344 observations. The 1--6 second cases varied by 100%
or more, so expected durations below the 5 second floor are not compared.
Set
`FSTESTS_TIME_WARN_PCT`, `FSTESTS_TIME_FAIL_PCT` and
`FSTESTS_TIME_FLOOR` to override the defaults. Cases absent from the file are
not checked, allowing new selections to run without inventing a reference.
Set `FSTESTS_TIME_BUDGETS=/path/to/file` for another expected-time file or
`FSTESTS_NO_TIME_CHECK=1` to disable duration checks (a missing file also
disables them). The `guest_env` workflow input passes any of these variables
to the VM.

Refresh the file after an rc tag appears by selecting the exact newest tag and
running the full selection plus at least three quick selections:

```bash
tag=$(tests/fstests_newest_tag.sh)
gh workflow run test-kernel.yml -R hclee/linux-ntfs-tests --ref master \
  -f ref="$tag" -f tests=xfstests_github \
  -f distro=ubuntu-24.04 -f flavour=lockdep
gh workflow run test-kernel.yml -R hclee/linux-ntfs-tests --ref master \
  -f ref="$tag" -f tests=xfstests_quick \
  -f distro=ubuntu-24.04 -f flavour=lockdep
# Dispatch two more identical quick runs, waiting at least 70 seconds
# between dispatches.
```

After both runs finish, generate the rolling file from their artifact logs.
Completed cases contribute timings; failed or skipped cases remain absent,
even if the overall run failed for an unrelated kernel-content reason:

```bash
tests/fstests_times.py refresh \
  --tag "$tag" --runs FULL_RUN_ID QUICK_RUN_ID QUICK_RUN_ID QUICK_RUN_ID \
  --expected tests/expected/xfstests-times.txt
```

The refresh command uses the per-case median across every completed sample;
failed and skipped cases do not enter the baseline. A single rolling file is
used so a newer reference cannot accidentally leave per-tag files competing
for selection.

Review a patch series by comparing completed Actions results with that
reference. A change is reported only when the median differs by at least the
larger of 10 seconds or 50%, and at least two samples cross the same threshold:

```bash
tests/fstests_times.py report --runs RUN_ID [RUN_ID ...] \
  --expected tests/expected/xfstests-times.txt
```

The report is sorted by percentage impact and includes the delta and source
run IDs. `--pct`, `--floor` and `--repeat-count` tune the report's noise rule.
The regular job log remains the source of complete per-case timings. The
Actions run page emits only warning annotations and, only when warnings
exist, a compact warning-only summary; it does not duplicate PASS, FAIL or the
full table. The cross-run report stays local because adding `actions:read`
API traffic to every test job would add workflow complexity without improving
the per-run result.
The guest runs its own udev daemon on a private `/run` so device-mapper
operations do not wait for the host's udev.
For `xfstests_github`, the VM attaches two 10 GiB sparse disk images in the
work directory, instead of keeping the test and scratch devices on tmpfs.
The images are removed after the VM exits. Use a disk-backed work directory
with enough free space: sparse images do not reserve their full capacity, and
the GitHub-hosted runner may have less free space than their combined sizes.

The same from a shell, here v8 of the short write fix plus the proposed
change on top of it:

```bash
gh workflow run test-kernel.yml -R xerrni/linux-ntfs \
    -f patches="https://lore.kernel.org/all/20261120023504.4134966-1-zhanxusheng1024@gmail.com/ patches/v8-zero-for-a-killed-writer.diff" \
    -f tests="killed_write_mmap short_write_size"
```

Starting a run needs write access to the repository, so in a fork first
enable Actions on the fork's Actions tab. The run's summary page shows the
commits tested and one result line per test; the guest logs are an artifact
of the run. A run with five tests took five minutes at the time of writing.
Locally the same steps are `vm/apply_patches.sh`,
`vm/build_kernel.sh` and `tests/run_reproducers.sh`.

## CI

`.github/workflows/ci.yml` lints on Arch Linux, Fedora, Debian testing and
Ubuntu 26.04 on every push and pull request. The `ntfs-next` jobs build
ntfs-next as a debug kernel and run the reproducers under KVM on Arch Linux
and on Ubuntu 26.04, split over four runners per distribution. The results
job of each distribution fails when a result differs from
`tests/expected/ntfs-next.txt`: a regression, or a fix that reached
ntfs-next (then update the file). It runs on pushes to master, on pull
requests, weekly and by hand (workflow_dispatch); changes to Markdown files
alone start nothing. Each runner uploads its test logs as an artifact. At the
time of writing a run with a warm compiler cache takes 15 minutes, most of it
ntfs_compressed_stages, whose run time varies between 5 and 11 minutes from
runner to runner.

## Licence

GPL-2.0-or-later (see `LICENSE`; each file carries an SPDX line), so the
tests can move into xfstests, kernel selftests or ntfsprogs-plus unchanged.

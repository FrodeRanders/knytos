# Experimental QEMU timer probe

These GPL-2.0-or-later sources add bounded timing observations to the exact
official QEMU 11.1.3 source identities checked by `apply.py`. They are hosted
diagnostics, outside the guest runtime and production build. Read the
[plan](../../../docs/plans/erlang-m5-qemu-expiry.md) and
[qualification](../../../docs/reports/investigations/2026-12-20-erts-qemu-expiry.md)
before using their results.

Build an unmodified source baseline first. Apply with:

```sh
python3 ports/erts/qemu-probe/apply.py --source QEMU_SOURCE \
  --patch OUTPUT.patch --record OUTPUT.json
python3 ports/erts/tests/check-qemu-expiry-probe.py \
  --qemu-source QEMU_SOURCE --output NEW_TEST_DIRECTORY
```

Keep the baseline and diagnostic build configuration, dependency selection and
library lists together. macOS builds must retain the selected SDK and explicit
pkg-config directories through Meson regeneration. The recorded profile uses
`g_poll` with the original upward millisecond conversion; other backends require
separate qualification. Do not install over the normal emulator.

`context.h` retains only scalars in 16 fixed callback slots per thread-local
poll epoch. `probe.c` samples clocks around the existing poll and timer batch,
preserves errno, and publishes after the batch. Overflow and foreign/unknown
context cannot establish a match. Trace field units are nanoseconds; they do
not promise nanosecond sampling accuracy. Logging and clock reads perturb the
execution being measured.

The separate Darwin host probe leaves QEMU unchanged:

```sh
python3 ports/erts/tests/run-host-poll.py --output NEW_DIRECTORY
python3 ports/erts/tests/check-host-poll.py NEW_DIRECTORY/result.json \
  --output CHECK.json
```

It builds UBSan API controls and an optimized, fixed 4,800-observation campaign
against the identified Homebrew GLib, using SDK 26.5. GLib, direct Darwin select
and direct poll retain the same pipe owner and positive 1/2-ms budgets. Signed
wall/CPU estimates preserve clock-only effects; they do not separate actual
blocking from wake-to-run scheduling. See the [host plan](../../../docs/plans/erlang-m5-host-poll.md)
and [results](../../../docs/reports/investigations/2026-12-20-erts-host-poll.md).

Add `--timer-policy` to select the separate absolute Mach one-shot comparison;
analyze it with `ports/erts/tests/check-host-timer-policy.py RUN/result.json
--output CHECK.json`. It varies default/critical timer flags, captures requested
QoS, and retains exact epochs/deadlines through EINTR and delete receipts.
The [plan](../../../docs/plans/erlang-m5-host-timer-policy.md) and
[results](../../../docs/reports/investigations/2026-12-20-erts-host-timer-policy.md)
define its scope. It does not install a QEMU wait backend.

## Darwin main-loop wait

The [native comparison](../../../docs/plans/erlang-m5-darwin-poll.md) uses
an alternative main-loop wait in an isolated QEMU 11.1.3 build. Use a fresh
source tree without the trace patch. The builder edits that disposable tree
in place and saves two executables with their corresponding JSON identities.
It never installs either executable. The timer backend is selected by binary,
so changing the runner's default QEMU or the host's timer policy is unnecessary.

Use the [recorded source and offline build profile](../../../docs/reports/investigations/2026-12-20-erts-qemu-expiry.md#execution-profiles-and-preparation).
The [build record](../../../docs/reports/investigations/evidence/2026-12-26-erts-darwin-poll/builds/host.json)
includes the exact configure arguments, source URL, hashes and excluded EDK2
symlink. Place the matching archive and wheel in `target`. The commands below
use a fresh directory there, SDK 26.5 and Homebrew libraries. Run them from
the repository root. The host control executable has a five-second limit.

```sh
export PKG_CONFIG_LIBDIR=/opt/homebrew/lib/pkgconfig:/opt/homebrew/share/pkgconfig
export SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk
export MACOSX_DEPLOYMENT_TARGET=26.0
unset PKG_CONFIG_PATH
python3 - <<'PY'
import hashlib, json, os, shlex, shutil, subprocess, tarfile
from pathlib import Path
meta = json.loads(Path('docs/reports/investigations/evidence/2026-12-26-erts-darwin-poll/builds/host.json').read_text())
root = Path('target').resolve()
source = root / 'qemu-11.1.3'
archive = root / 'qemu-11.1.3.tar.xz'
wheel = root / 'wheel-0.45.1-py3-none-any.whl'
for path in (archive, wheel):
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta['inputs'][path.name]:
        raise ValueError(path)
source.mkdir()
with tarfile.open(archive, 'r|xz') as tree:
    for member in tree:
        if member.name != meta['excluded_absolute_link']:
            tree.extract(member, root, filter='data')
shutil.copy(wheel, source / 'python/wheels')
build = root / 'qemu-build'
build.mkdir()
args = shlex.split(meta['configure'])[2:-1]
env = dict(os.environ, CC='/usr/bin/clang', CXX='/usr/bin/clang++')
subprocess.run([source / 'configure', *args], cwd=build, env=env, check=True)
PY
clang -std=c11 -O1 -Wall -Wextra -Werror -fsanitize=undefined \
  -fno-sanitize-recover=all ports/erts/tests/darwin-poll.c \
  $(pkg-config --cflags --libs glib-2.0) -o target/darwin-poll-test
python3 -c 'import subprocess; subprocess.run(["target/darwin-poll-test"], check=True, timeout=5)'
python3 ports/erts/qemu-probe/build-darwin-poll.py \
  --build target/qemu-build --output PAIR
```

For the original per-read workload, use the same qualified `PLATFORM` export
as the [service build](../../../docs/reference/erts-boot-probe.md#packaged-persistent-service).
Run from the repository root. Replace the uppercase directory names with
fresh paths. The original source and current batched module share a name.
Keep their application directories separate.

```sh
mkdir ORIGINAL_EBIN
erlc +deterministic +no_debug_info +no_line_info -DKNYTOS_ERTS_NATIVE \
  -o ORIGINAL_EBIN docs/plans/evidence/erts-clock-refresh/sources/ports/erts/tests/clock_refresh_service.erl
cp ports/erts/tests/clock_refresh_service.app ORIGINAL_EBIN/
python3 ports/erts/build-boot-probe.py --platform-build PLATFORM \
  --workload service --application-dir ORIGINAL_EBIN --boot-timeout-ms 30000 \
  --normal-schedulers 2 --output ORIGINAL_BUILD
python3 ports/libc/run-tests.py --erts-boot-probe-only \
  --erts-boot-probe-elf ORIGINAL_BUILD/beam-boot.elf \
  --erts-service-record 'clock_refresh_service ready workers=4 reads=12000 idle_ms=6500 schedulers=2' \
  --picolibc-source .dependencies/picolibc --smp 2 --disk-size-mib 64 \
  --resource-policy crates/catten/src/resource_policy/erts_kernel.rs \
  --qemu-binary PAIR/mach --qemu-build-record PAIR/mach.json --output RUN
python3 ports/erts/tests/check-clock-refresh-service.py RUN/result.json \
  --build-manifest ORIGINAL_BUILD/result.json --timer-per-read
```

Use `PAIR/baseline` and `PAIR/baseline.json` for the upstream control.
Omit both QEMU options for the installed emulator. Keep the histogram fixture
and full batched campaign separate. Only the original fixture takes
`--timer-per-read`. The current batched verifier still requires the managed
dictionary exercise. See the [wait contract and limits](../../../docs/reference/erts-boot-probe.md#darwin-main-loop-wait).

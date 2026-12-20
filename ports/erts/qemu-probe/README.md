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

# Native ERTS terminal exit

Qualified 2026-11-29 on `feature/erlang-runtime`, based on `3c48d82b` plus
the inputs in the [manifest](../../plans/evidence/erts-terminal-exit/summary.json).

Actual common `erts_exit` and `erts_flush_exit` now take a bounded native report
and whole-domain abort, retaining complete containing owners. The real global
allocator initializer links without any of the six former legacy shutdown
providers. This closes its selected link boundary; global initialization was
not executed. Graceful halt, flushing and crash dumps remain separate work.

The complete campaign passes **118 signed fixtures and three controls**,
including all seven new terminal cases. Every new case retains a real payload,
main carrier and held instance mutex through one report attempt and abort,
without a C finalizer or carrier release. The worker's exact address-space abort
is observed. See the [guest result](../../plans/evidence/erts-terminal-exit/guest-result.json)
and [serial capture](../../plans/evidence/erts-terminal-exit/serial.txt).

Read-only [disk inspection](../../plans/evidence/erts-terminal-exit/disk-inspection.json)
verifies all **145 payloads**, disjoint allocations and the exact persisted
reachable bitmap on the explicit **32 MiB** disk, leaving **13218 free blocks**.
The reviewed 128-slot campaign profile and original observation deadlines
remain in effect, with no case filtering. Default capacities and persistent
interruption/recovery qualification are unchanged.

## Terminal policy and link closure

Native `erts_exit_vv` reports the requested code, flush flag and captured
initialization marker, then aborts the whole domain. Zero status, flush requests
and initialized markers all follow this policy. Native code never enters the
upstream shared exit fence, cleanup, NIF halt handlers, crash dump or C exit
epilogue. An orphan `erts_exit_epilogue` rejects through the existing bounded
thread-fatal boundary. Nonnative source behavior is preserved.

The report uses private stack storage, no allocation, stdio, common term
formatter or shared mutable formatting state. Format scanning stops at 160
bytes, string arguments at 48 bytes, and the complete console write at 240
bytes including newline. Supported conversions are `%s`, `%d`, `%u` and `%%`.
Full-width scalar values are demonstrated in the bounded test message, and
control characters are sanitized. Unsupported or incomplete conversions stop
with an explicit marker before reading an argument of unknown type. Failed
output still aborts. Earlier caller output, including upstream usage text, is
outside this report's bound.

The unwrapped [consumer](../../plans/evidence/erts-terminal-exit/consumer.c)
retains real `erts_alloc_init`, `erts_exit`, `erts_flush_exit` and
`erts_exit_epilogue`. Its [symbol capture](../../plans/evidence/erts-terminal-exit/retained-symbols.txt)
also retains the real scheduler preallocator and timer-size query. Three
omission controls reject missing common initialization, common allocator and
native diagnostic providers. ELF checks retain no unresolved strong imports;
only the existing optional weak `getentropy` probe remains.

All six former dependency names are absent from the consumer, rather than
supplied by dummy definitions: `sys_tty_reset`, `erts_exit_flush_async`,
`erl_crash_dump_v`, `erts_msacc_enabled`, `erts_msacc_key` and
`erts_code_ix_finalize_wait`. See [configure](../../plans/evidence/erts-terminal-exit/configure-result.json),
[qualification](../../plans/evidence/erts-terminal-exit/terminal-exit-result.json)
and [commands](../../plans/evidence/erts-terminal-exit/commands.json).

## Executed ownership checks

| Case | Executed boundary |
| --- | --- |
| 186 | Actual exit reports `INT_MIN` status and signed argument, `UINT_MAX` and escaped percent without narrowing |
| 187 | Worker exit with zero requested status still aborts the exact domain; its string control character is sanitized |
| 188 | Actual flush-exit request with a long format produces a bounded truncated report and aborts |
| 189 | Injected initialized marker follows the terminal path without invoking runtime cleanup |
| 190 | Unsupported `%T` with no argument emits its marker without consuming a term argument |
| 191 | NULL format and injected output failure still abort |
| 192 | Orphan exit epilogue rejects through bounded fatal reporting |

Each domain checks unchanged common allocator bytes, the live payload's exact
contents, unchanged backing count, no aligned carrier free and a still-held
native mutex. Main's only continuation after accepted worker creation is exact
join; no successful join or local release is observed in the worker-abort case.
Its complete static owner and argument remain live until domain abort. The
initialized field is an injected phase marker, not an initialized scheduler,
NIF or managed-progress experiment.

This is terminal retention, not graceful status-zero halt, successful flushing,
physical retirement or arbitrary ERTS enclosing lock/IRQ qualification.
Concurrent exit arbitration and reentrant console contexts remain unqualified.
There is no new capability owner, cleanup family, runtime ABI or persistent
format. Global allocator execution still requires real startup configuration,
early state and containing owner/admission/lifetime qualification.

The initial generated Make build failed because `erl_init.c` did not include
the new helper declaration. Its [raw log](../../plans/evidence/erts-terminal-exit/failed-missing-header-make.txt),
[exact source](../../plans/evidence/erts-terminal-exit/failed-missing-header-erl_init.c),
[patch](../../plans/evidence/erts-terminal-exit/failed-missing-header.patch) and
[identity](../../plans/evidence/erts-terminal-exit/failed-build-result.json)
remain separate. Adding the explicit native diagnostic header corrects that
error. The fresh corrected export passes strict whole-common and fixture
C11/`-Wextra`/`-Werror` compilation and source-preservation checks. The signed
campaign passes without a failed guest repeat; historical failures are unchanged.

## Reproduce and artifact identities

Use clean OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Outputs must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake --native-block-alloc \
  --native-alloc-prereqs --native-terminal-exit --clock-sample-age-ms 5000 \
  --otp-source .dependencies/otp-29.1.2 --picolibc-source .dependencies/picolibc \
  --output /fresh/terminal-exit
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/terminal-exit --smp 2 --disk-size-mib 32 \
  --resource-policy "$PWD/crates/catten/src/resource_policy/deployment_campaign.rs" \
  --otp-source "$PWD/.dependencies/otp-29.1.2" \
  --picolibc-source "$PWD/.dependencies/picolibc" --output /fresh/terminal-exit-guest
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/terminal-exit-guest/disk.img --output /fresh/terminal-exit-guest/disk-inspection.json
```

| Artifact | SHA-256 |
| --- | --- |
| Common allocator/init archive | `873e483033d017952c91dac3929b6a84e4cfd13fd7c854ccd961aa14a5863e9c` |
| Native ethread SDK archive | `bfe0d61ffcbf7885d6f32f0929574648603319c4ba4dc0880a3ed36ffca7f236` |
| Retained consumer ELF | `2d843f26d97a1ee46c9e4614e443c6665753a0a881aa4aaf8096191bb13baa5f` |
| Kernel | `ecd0325ddbaea7a7730d3b151c1ff67fb8bd777aa3fe9348f0d86a7e3b0674ac` |
| Signed boot image | `4cc66147d5842155c310c3d4669e0a8f12969e72a5a28444d5c8b766f29105e0` |
| Final disk | `d8000c2f262e6a65f7ec9a5a844302ab7e30ae07889abf64fcfc404e7f0358be` |
| Deployment campaign policy | `3e5ae48ac72a105bfbdde34f92910c7ada8004c7b49c576cb5ee604bf7aad735` |

Python compilation, mode rejection, workspace formatting, whitespace,
documentation-link and final source/evidence-hash checks pass. Complete early
startup, global allocator execution, coordinated halt and complete ERTS boot
remain open in the living M5 plan.

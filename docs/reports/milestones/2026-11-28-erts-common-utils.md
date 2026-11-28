# Common ERTS utilities and caller-owned terms

Observed 2026-11-28 on `feature/erlang-runtime`, based on `59995597` plus the
inputs in the [manifest](../../plans/evidence/erts-common-utils/summary.json).

The native profile builds real common `utils.o` and `big.o` and executes the
common print dispatcher and primitive term builders on startup and an actual
ERTS worker. It supplies an opaque native vector record, actual finite-value
classification and explicit rejection of descriptor formatting and libc tuning.
Full allocator/carrier operation and emulator startup remain open.

The complete signed campaign passes **53 fixtures and three controls** in one
fresh guest, without case filtering or extended deadlines. Both new utility
variants report `released_blocks=0 remaining_blocks=0` after exact worker join.
The [guest result](../../plans/evidence/erts-common-utils/guest-result.json) and
[serial capture](../../plans/evidence/erts-common-utils/serial.txt) retain the
observations. Read-only [disk inspection](../../plans/evidence/erts-common-utils/disk-inspection.json)
verifies all 80 payload hashes, disjoint live allocations and exact agreement
with the persisted bitmap on the unchanged 16 MiB store, leaving 5,155 free
blocks. This is not a persistent I/O interruption/recovery qualification.

## Reproduce

Use OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Output directories must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/native-utils
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/native-utils --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/native-utils-guest
```

The generated upstream Make builds both actual common objects. Both sources
also compile with strict metadata-preflight flags, without pointer-sign warning
suppression. `big.c` remains byte-identical to its pin. Native-macro removal
preserves nonnative utility/header source; comparison normalizes the directive
spacing introduced when `unifdef` rewrites a retained `#elif`, while preserving
literal whitespace. Independent static assertions check the native vector's
field types, size, alignment and offsets against the original LP64 record.

Both actual internal-library variants link real utility consumers. All six
omission controls reject the intended missing common utility, bignum helper or
internal formatter. ELF checks accept no unresolved strong import; the SDK's
optional weak `getentropy` probe retains its earlier qualification. See the
[configure result](../../plans/evidence/erts-common-utils/configure-result.json)
and [utility result](../../plans/evidence/erts-common-utils/utils-result.json).

## Ownership and behavior

The native `SysIOVec` is a borrowed opaque byte span with a `void *` base and
`size_t` length. Its layout grants no descriptors, POSIX I/O or capability
ownership. The native `erts_isfinite` alias uses actual C SDK classification;
the fixture checks finite extrema, subnormal, signed zero, infinities and NaN.
This establishes neither floating-point exception nor rounding-mode control.

The actual common `erts_print` dispatches to fixed/bounded/dynamic buffers,
callbacks, stdout/stderr and the native fixed FILE stream. The fixture checks
varargs limits, bounded truncation, callback success and callback failure after
one consumed byte. Failure propagates exactly once without retry. A real
dynamic-buffer growth callback rejects, producing upstream's `-ENOMEM`, cleared
visible string and retained backing/length. Neither failure promises output
rollback. Descriptor selection rejects before formatting with `-ENOTSUP` and
`errno=ENOTSUP`; the internal library's direct descriptor formatter remains a
link rejection. Native libc tuning returns the upstream unsupported value zero
without mutation; startup initializes unknown option statistics before worker
publication and worker observations remain `-1`.

The term fixture first queries required heap words, then allocates actual C
heap memory with guard words. It checks unsigned maximum and signed minimum
bignums, small integer bounds, cons, byte string, list order, invalid byte-list
classification, empty lists, exact heap advancement and unchanged guards.
Every term borrows that one allocation until its last observation; no term
escapes the scope or survives `free`. These internal helpers require sufficient
aligned capacity and valid caller lengths/references. They do not provide a
process heap, bounds admission, atom table, global literals or GC.

Each variant executes these checks on startup and an actual native ERTS worker.
Startup retains its stack argument through exact join, then shuts down the
native thread table and clears thread-event state. Per-call C allocation counts
return to their entry baseline, and terminal normal C exit retains no block.
This uses the existing Rust-owned C allocation list and adds no capability owner
or cleanup family. See the [current contract](../../../ports/erts/README.md#common-utilities-and-caller-owned-terms)
and existing C18 row.

## Earlier gates and remaining work

The [carrier preflight](../../plans/evidence/erts-common-utils/preflight/carrier-link.txt)
retains the unresolved real thread-progress, atom, shutdown, reporting and
allocator dependencies of a full AFIT startup attempt. It executed no guest.
The [strict utility compile](../../plans/evidence/erts-common-utils/preflight/utils-compile.txt)
rejected the fallback vector's `char *` assignments from unsigned byte pointers.
The [bignum compile](../../plans/evidence/erts-common-utils/preflight/big-compile.txt)
rejected the missing `erts_isfinite` alias. A diagnostic-only temporary utility
copy and warning suppression helped inspect dependency closure; no such object
is accepted in final qualification. The
[preflight summary](../../plans/evidence/erts-common-utils/preflight/summary.json)
records available captures and their limits, including the first preservation
verifier's directive-spacing rejection. Its diagnostic text is recorded in the
summary; the complete original process output was not retained. These are
separate from passing checks.

This step qualifies selected common utilities, not full allocator initialization
or general big-number arithmetic. Tuple construction still needs real global
literals. Atom publication, carrier allocation/migration, thread progress,
process heaps/GC, full shutdown, complete ERTS startup, matching host bootstrap
and refresh ownership remain M5 work. Arbitrary enclosing locks, IRQ/signal
contexts, forced termination and physical root retirement remain unqualified.

| Artifact | SHA-256 |
| --- | --- |
| Common utility/bignum archive | `24086773d9230a001da53503ea0108bfc3e37ad2655ba0075323687f457a9af5` |
| Guest kernel | `ad03bf96c32e39b383a520ecd4d0b8a751c53d6abd272634c145e1df2dd6bb9a` |
| Guest boot image | `12767c51128bf50ed0efade4f47abc53f23f235e7e89777ce3a50d4edd591729` |
| Final data disk | `a91810c93d76fcdbd7c6328a9dafc028397492d760b0b142d9a0e51fd46d1cb1` |

The manifest retains source/evidence hashes; the guest result retains signed
image, firmware and QEMU identities. The campaign baseline runs the required
signed AArch64 service build. Python compilation, mode rejection and workspace
formatting checks pass. Binaries/disks remain unversioned; relevant diagnostics,
metadata and payload identities are retained in the linked evidence.

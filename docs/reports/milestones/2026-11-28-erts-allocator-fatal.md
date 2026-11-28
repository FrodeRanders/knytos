# Terminal ERTS allocator failures

Observed 2026-11-28 on `feature/erlang-runtime`, based on `cb33183b` plus the
inputs in the [manifest](../../plans/evidence/erts-allocator-fatal/summary.json).

The native profile routes all five real common allocator fatal helpers through
one bounded scalar diagnostic and domain abort. This closes their dependency
on incomplete whole-emulator shutdown without replacing common entry points or
releasing an original resize allocation. Full allocator initialization, carrier
operation and normal emulator shutdown remain open.

The complete signed campaign passes **61 fixtures and three controls** in one
fresh guest, including all eight terminal allocator cases. There is no case
filtering, disk increase or extended deadline. The
[guest result](../../plans/evidence/erts-allocator-fatal/guest-result.json) and
[serial capture](../../plans/evidence/erts-allocator-fatal/serial.txt) retain
exact reports, unchanged original-byte observations and domain aborts. Read-only
[disk inspection](../../plans/evidence/erts-allocator-fatal/disk-inspection.json)
verifies all 88 payload hashes, disjoint live allocations and the exact persisted
bitmap on the unchanged 16 MiB store, leaving 3,125 free blocks. This does not
qualify persistent I/O interruption recovery.

## Reproduce

Use OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Output directories must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal \
  --clock-sample-age-ms 5000 --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output /fresh/allocator-fatal
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/allocator-fatal --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/allocator-fatal-guest
```

Generated upstream Make builds actual `erl_alloc.o`; a second compilation uses
strict metadata-preflight flags. The retained consumer includes real
`erts_alc_fatal_error`, both allocation ENOMEM helpers and both resize ENOMEM
helpers. It checks the allocator type's actual unsigned 32-bit identity and
links against the native diagnostic and real system allocation backend. Three
omission controls reject missing common code, the diagnostic and the system
provider. A separately compiled original allocator still rejects its unresolved
`erts_exit` dependency; it is a control, never a substitute provider.

The native-macro removal check preserves nonnative source and literal
whitespace. Exact source identity remains required when the optional mode is
absent. The now-unused optimized native name helper is excluded; its nonnative
and DEBUG definitions remain. ELF checks accept no unresolved strong imports;
the SDK's optional weak `getentropy` probe retains its previous qualification.
See the [configure result](../../plans/evidence/erts-allocator-fatal/configure-result.json)
and [fatal helper result](../../plans/evidence/erts-allocator-fatal/fatal-result.json).

## Terminal ownership and diagnostics

Native `erts_alc_fatal_error` preserves the signed error/operation, unsigned
32-bit type and full-width size. It reads a size vararg only for the existing
NOMEM contract. It never indexes allocator tables or reads a type name, so
uninitialized metadata, an out-of-range type and an unknown error can still
produce bounded numeric context. Ordinary cases preserve the real wrapper's
type-to-number conversion and allocation-versus-resize operation.

The shared native reporter uses stack storage and decimal conversion with one
newline-terminated console write, followed by domain abort even when output
fails. It performs no allocation, stdio formatting, crash dumping, NIF cleanup,
thread-progress waiting or original-block release. Existing thread-fatal and
assertion reports use the same signed conversion through the expanded unsigned
helper. The console transport remains serialized and nonreentrant; this does
not establish IRQ/signal safety or safety beneath arbitrary outer locks.

All eight new domains retain a real 64-byte system allocation with checked
contents through the abort observer. The allocation and resize cases first
exercise actual maximum-size rejection; resize rejection preserves the original
block. This is arithmetic/layout rejection, not a heap-saturation experiment.
The remaining domains cover direct common number helpers, a maximum unsigned
type, the first type above the generated bound, signed error/operation extrema,
zero size, a size above signed 64-bit range and failed diagnostic output.
Non-NOMEM calls deliberately supply no size vararg.

The worker domain initializes actual ethread state and owns a mutex while
startup holds stderr. The accepted worker and its argument remain owned through
the creation/join path until domain abort. Fatal reporting
must not acquire that FILE lock, return successfully or run C finalizers. The
observer requires one exact report, unchanged allocation count and intact
original bytes before delegating to real abort. The runner observes the kernel's
whole-domain abort message for this worker case. Test-only console/abort wrappers
observe the boundary; neither replaces a common allocator function.

These byte, mutex, worker and stack owners remain live through terminal abort.
They are not reported as successfully cleaned up on the failing stack. No
capability owner, cleanup family or syscall/runtime ABI is added. See the
[current contract](../../../ports/erts/README.md#terminal-allocator-failures)
and existing C18 row.

## Earlier gates and remaining work

The [initial Make diagnostic](../../plans/evidence/erts-allocator-fatal/preflight/include-failed.txt)
rejected the missing native diagnostic declaration. After its explicit include,
the [strict compile](../../plans/evidence/erts-allocator-fatal/preflight/unused-helper-failed.txt)
rejected the name helper unused by native optimized reporting. Neither failure
executed a guest. The [preflight summary](../../plans/evidence/erts-allocator-fatal/preflight/summary.json)
retains diagnostic excerpts, source-patch reconstructions and their capture
limits separately from passing checks.

This qualifies the common fatal allocation path and its containing native
domain termination, not full `erts_alloc_init` or the typed dispatch tables.
Other direct `erts_exit` calls, global literals, atom publication, thread
progress, carriers/migration, process heaps/GC, normal shutdown, complete ERTS
startup and refresh ownership remain M5 work. Simultaneous terminal callers,
arbitrary outer lock/IRQ/signal contexts, restart and physical root retirement
remain unqualified.

| Artifact | SHA-256 |
| --- | --- |
| Common allocator fatal archive | `f06e80a74d71dcde3797745f734658c1986cc33889f534ee117744cd4a25c9bf` |
| Guest kernel | `fbc9ba48a061db2d1551def1934cbac763da81f2acc977f2251fb995ceff9e9f` |
| Guest boot image | `6818a6338c7a0b4b6447691d71952606eec30b2afa2795a049d6ae2cb37b4644` |
| Final data disk | `722898971dfda50954d54e3c394c94fdccbc20c2bc73f175b7257d930d53a48d` |

The manifest retains source/evidence hashes; the guest result retains signed
image, firmware and QEMU identities. The campaign baseline runs the required
signed AArch64 service build. Python compilation, mode rejection and workspace
formatting checks pass. Binaries/disks remain unversioned; relevant diagnostics,
metadata and payload identities are retained in the linked evidence.

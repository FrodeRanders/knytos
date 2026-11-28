# Common ERTS allocator utility bootstrap

Observed 2026-11-28 on `feature/erlang-runtime`, based on `dead7dc5` plus the
inputs in the [manifest](../../plans/evidence/erts-allocator-bootstrap/summary.json).

The native profile executes real common `erts_alcu_init` with a retained mutex
and routes real common `erts_thr_fatal_error` through bounded native diagnostics
and domain abort. This qualifies utility initialization and its terminal
boundaries, not full `erts_alloc_init`, carrier operations or emulator boot.

The final combined campaign passes **51 fixtures and three controls** in one
fresh guest. All eight new fixtures pass, including the worker handoff, maximum
rounding input and six terminal rejections. Both successful bootstrap domains
report exactly one C allocation released and zero remaining blocks. See the
[configure result](../../plans/evidence/erts-allocator-bootstrap/configure-result.json),
[common bootstrap result](../../plans/evidence/erts-allocator-bootstrap/alcu-result.json),
[guest result](../../plans/evidence/erts-allocator-bootstrap/guest-result.json) and
[serial capture](../../plans/evidence/erts-allocator-bootstrap/serial.txt).
Read-only inspection verifies all 78 object payload hashes, disjoint live
allocations and the exact reachable bitmap on the unchanged 16 MiB store; the
[inspection](../../plans/evidence/erts-allocator-bootstrap/disk-inspection.json)
retains their identities. There is no case filtering or extended deadline.

## Reproduce

Use OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d`, Picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`, the pinned Rust toolchain
and host `unifdef`. Output directories must be fresh and contain no whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --clock-sample-age-ms 5000 --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output /fresh/native-alcu-init
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/native-alcu-init --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/native-alcu-init-guest
```

The generated upstream Make builds actual `erl_alloc_util.o` and `erl_init.o`.
The resulting archive retains the common entry points and links against real
native ethread code. Omission controls reject missing common code, the common
fatal handler and the ethread backend. Both common sources also compile under
the strict metadata-preflight flags. No common replacement function, fabricated
platform behavior or unresolved strong import is accepted; the SDK's optional
weak `getentropy` probe retains its previous qualification.

## Preparation, commit and terminal handling

Native initialization permits one startup commit. It rejects a worker before
reading startup's mutable state, then checks reentry, null input and overflow
of the common carrier-size rounding before any pool/configuration mutation.
It prepares the common atom-initialization mutex first. The remaining common
local writes are infallible, ending in the original `initialized` assignment.
The complete mutex owner remains retained in the existing Rust-owned C heap.
There is no reconstructed owner, rollback ladder or retry of a failed prefix.

The common thread-fatal handler preserves the operation and numeric error in
the existing bounded native report and aborts. `ENOMEM` follows that same path;
it does not enter whole-emulator crash-dump cleanup, `strerror` or stdio while
the containing runtime may be incomplete or hold a lock. Diagnostic failure
still aborts, without replay, C finalizers or worker teardown on that stack.
The existing diagnostic's ordinary-userspace/nonreentrant-console limitation
continues to apply.

Both patches affect native branches only. Removing the native macro preserves
pinned nonnative source lines, including string-literal whitespace. Moving
mutex preparation changes only native initialization order. It adds no kernel
capability, syscall ABI or cleanup family. See the
[current contract](../../../ports/erts/README.md#common-allocator-utility-bootstrap)
and the existing C18 qualification row.

## Fixture scope

The success fixture performs real common thread early initialization, common
allocator utility initialization, native thread late initialization and an
actual ERTS worker handoff. Test-only wrapping borrows the common initializer's
mutex pointer while delegating its creation to the actual backend. Startup
holds that mutex while the worker signals its fixture event, then releases it
for the worker's protected write. Startup retains the stack argument through
the exact join, destroys the fixture event and clears thread-event state. The
common mutex remains live and usable; the fixture never adopts or destroys it.
Normal C exit must release exactly that one retained plain allocation.

Separate domains exercise repeated initialization, worker invocation, null
input, rounding overflow, failed mutex preparation and failed diagnostics.
Their abort observer checks untouched input, exact preparation counts and the
actual bounded operation/error record before delegating to domain abort.
Invalid input admits no mutex. Failed mutex preparation takes one attempt and
retains no new C allocation. Reentry preserves the existing owner. The worker
rejection deliberately retains the containing domain and its outstanding
fixture work through abort; it is not reported as early cleanup or physical
quiescence. Another domain accepts the largest representable rounding input,
retaining one mutex without allocating a carrier. Fault hooks exist only at the
fixture link boundary.

## Earlier gates and limits

The [initial link preflight](../../plans/evidence/erts-allocator-bootstrap/preflight/link.txt)
against the preceding profile rejected `erts_alcu_init` because
`erts_thr_fatal_error` was unresolved. The new native common handler closes
that dependency without replacing the common initializer. A targeted fixture
compile then rejected an unqualified `ethr_extensions.h` include; the final
fixture uses the actual staged `knytos/ethr_extensions.h`. Its
[diagnostic](../../plans/evidence/erts-allocator-bootstrap/preflight/fixture-build.txt)
and source identity remain separate from passing validation. Neither preflight
executed a guest.

This does not execute full allocator initialization, atom publication, carrier
allocation/migration or all enclosing ERTS callers. It qualifies neither
IRQ/signal or arbitrary lock safety nor physical root retirement, restart or
interruption recovery. CPU topology, later startup, I/O, refresh ownership,
capacity and matching host bootstrap remain M5 work.

| Artifact | SHA-256 |
| --- | --- |
| Common allocator utility/bootstrap archive | `ec33d253398c9926ac7aefd57e085a3372f4cec61145f2a4a5c12a247494d811` |
| Guest kernel | `296f8fee022351199a9f842ac84531e93dc8fb4da712f8888dff777b1ab24ad6` |
| Guest boot image | `4186fc57abf8bb78d4da0dfb18a40342f63b0b2f2574f7e38832f52a2e6e33e2` |
| Final data disk | `b9a4546601669c0b4ceb4c8d620d60b79f40ac9ebf73171ffa42829caba27a67` |

The manifest retains source/evidence hashes, while the guest result includes
firmware/QEMU and signed image identities. The campaign baseline runs the
required signed AArch64 service build. Python compilation and workspace
formatting pass. Full binaries/disks remain unversioned; relevant diagnostics,
metadata and payload identities are retained above. Disk inspection is not a
restart or interruption-recovery qualification.

# Native ERTS system allocator

Observed 2026-11-28 on `feature/erlang-runtime`, based on `4669e5d6` plus the
inputs in the [manifest](../../plans/evidence/erts-system-allocator/summary.json).

The selected native platform supplies all seven ordinary/aligned system
allocation functions through the existing Rust-owned C heap. The actual common
`erl_alloc.c` and `erl_alloc_util.c` build through upstream Make rules with real
aligned-carrier support. This qualifies the system boundary and common-object
build, not execution of full `erts_alloc_init` or emulator boot.

The final combined campaign passes **43 fixtures and three controls** in one
fresh guest. Both new allocator fixtures pass; the retained-allocation fixture
reports exactly two releases and zero remaining C blocks. See the
[configure result](../../plans/evidence/erts-system-allocator/configure-result.json),
[strict compilation](../../plans/evidence/erts-system-allocator/strict/result.json),
[guest result](../../plans/evidence/erts-system-allocator/guest-result.json) and
[serial capture](../../plans/evidence/erts-system-allocator/serial.txt).
Read-only inspection verifies all 70 final object payload hashes, disjoint live
allocations and the exact reachable bitmap on the unchanged 16 MiB store; the
[inspection](../../plans/evidence/erts-system-allocator/disk-inspection.json)
retains those identities. There is no case filtering or extended deadline.

## Reproduce

Use the pinned OTP 29.1.2 (`d199a49a01a2079afb6f2c5c9ae047cd4555e68d`),
Picolibc 1.8.12 (`2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`), Rust toolchain
and host `unifdef`. Use fresh output paths without whitespace.

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --clock-sample-age-ms 5000 --otp-source /path/to/otp29 \
  --picolibc-source /path/to/picolibc --output /fresh/native-sys-alloc
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/native-sys-alloc --smp 2 \
  --otp-source /path/to/otp29 --picolibc-source /path/to/picolibc \
  --output /fresh/native-sys-alloc-guest
```

The explicit backend marker propagates through configure's toolchain into
generated Make flags. Only the implemented native system object is added to
`OS_OBJS`. A genuine link retains all seven functions against their real pinned
declarations and the actual SDK. Archive omission and missing-backend/mseg
controls reject; no unresolved strong import is accepted. The previously
qualified weak `getentropy` constructor probe remains optional.

## Allocation and ownership

Ordinary allocation/reallocation/release delegate to the C heap, preserving
its zero/null semantics and original ownership on nonzero resize failure.
Initialization creates no second heap. The existing Rust allocation list
retains every actual layout, alignment and backing allocation while C uses its
byte pointer. This bridge adds no capability owner, mmap/mseg backend or cache.

ERTS aligned allocation accepts an arbitrary logical byte count. The bridge
validates nonzero power-of-two alignment and checks size rounding before calling
the C11 allocator. Invalid alignment returns `EINVAL`; overflow or allocation
failure returns `ENOMEM`. C heap statistics account the rounded request.
Aligned resize prepares a replacement first, copies only the smaller logical
range and releases the original only after preparation succeeds. Failure leaves
the original intact. Zero-size aligned replacement remains a freeable block.
Release delegates to the retained C heap owner instead of reconstructing a
layout from caller-supplied alignment. Ordinary C pointer/size validity remains
the caller's obligation.

The actual aligned implementation enables the common utility's native 16 KiB
carrier layout and header offset masks. It does not substitute a dummy mask for
the original failed assertions. The only common source adjustment marks a
captured variable that is used only by the unavailable mseg resize branch.
Native-macro removal preserves nonnative source; common `erl_alloc.c` remains
byte-identical to the pin. The [current contract](../../../ports/erts/README.md#native-system-allocator)
and existing C18 row record this local byte-ownership boundary.

## Preserved preflight failures

The initial strict common-object preflight compiled `erl_alloc.c` but rejected
`erl_alloc_util.c`: `create_flags` was set but unused, and
`MBC_ABLK_OFFSET_MASK` was undefined at its header-layout assertions. The retained
[diagnostic](../../plans/evidence/erts-system-allocator/preflight/allocator-utility.txt)
belongs to the preceding native profile without a system allocator backend.
The same strict `-Wall -Werror` preflight passes for both common objects and
the new native object, alongside their generated upstream Make build. These
are separate compiler invocations; the strict result retains its commands.

The first signed-campaign attempt stopped before guest boot while building
the new fixture. I omitted the `GET_ERL_ALLOC_UTIL_IMPL` selector required to
read the pinned header's private carrier constants. A targeted repeat then
rejected the combined constant assertion under `-Wconstant-logical-operand`.
The final fixture explicitly selects that header view and uses separate layout
assertions. The [failed campaign result](../../plans/evidence/erts-system-allocator/failed-build/guest-result.json),
original fixture snapshot and diagnostics are retained separately. The original
fixture bytes were reconstructed and verified against the first qualification's
recorded hash. These are compile
failures; neither observed native runtime behavior nor a storage failure.

## Native fixture coverage

One fixture calls the real seven-function bridge on startup and a registered
C SDK worker. It tests ordinary/aligned preparation failure, invalid alignment,
rounding overflow before allocation, grow/shrink byte preservation, null/zero
operations and actual 16 KiB carrier alignment. Link-only fault wrappers forward
successful operations to the real heap and inject a single failed request.
The original remains live through rejection; balanced success leaves zero C
blocks and requested bytes. Startup retains the worker's stack argument until
exact join. The fixture's private carrier-header view is used only for layout
checks, not replacement allocator functions.

A second fixture retains one seventeen-byte ordinary allocation and one
seventeen-byte logical aligned allocation, rounded to sixty-four bytes.
Before normal return it observes two live C blocks and 81 requested bytes.
The harness requires normal C exit to report exactly two releases and zero
remaining blocks. Production archives contain no fault hooks.

The unchanged C heap owner performs disposal after exact worker drain; no new
cleanup family is introduced. This is local C-byte disposal, not physical domain
retirement or capability/mapping cancellation. Actual mapping-failure injection,
integrated pressure, enclosing ERTS lock/IRQ contexts, full allocator startup,
carrier migration and whole-emulator allocation behavior remain unqualified.
CPU topology, later startup, I/O, refresh ownership, capacity and matching host
bootstrap also remain M5 work.

| Artifact | SHA-256 |
| --- | --- |
| Native system allocator archive | `780d7a8ead215b473d6555b422efa41ae8ce8dab4844a42221e815848f54096d` |
| Guest kernel | `32f443a7295e741dbb81e65d21e1128ed154294e2cc013978d63652b674895ef` |
| Guest boot image | `ed98c830555d8471745064f82f6cf75ef08b7ba97ea9fb36d3f8b72cf10d4acb` |
| Final data disk | `5d250cbd2857e7e7c307408ab7c3a4329f6eb2ce3f2cbe88f521f6649d80eed2` |

The manifest records source and evidence hashes, while the guest result retains
firmware/QEMU and signed image identities. Native symbol inspection confirms
exactly seven exports. The campaign baseline builds the signed AArch64 service
bundle with the required repository script. Workspace formatting and Python
compilation checks pass. Full executables/disks remain unversioned; relevant
metadata, diagnostics and payload identities are versioned above. Final disk
inspection is not a restart or interruption-recovery qualification.

# Captured firmware AML qualification, 30 December 2026

The restricted host interpreter now evaluates real DSDT bytes captured from
successful Knytos boots on QEMU Arm and Intel/AMD q35. Arm exposes PCI identity,
resource buffers, 128 raw routing rows and four static interrupt-link buffers.
Both x86 profiles expose identity/root resources, while routing reaches the
existing 4096-live-allocation cap and publishes no value. PCI-dependent link
queries and memory-dependent HPET status remain denied. These are explicit
remaining gates, not general native AML or device-admission qualification.

This checkpoint starts at `92c630db`. The [namespace contract](../../reference/acpi-namespace.md),
[probe instructions](../../../tools/aml-probe/README.md) and
[boot-mode contract](../../reference/boot-modes.md#captured-aml-fixture) describe
current behavior. [Validation metadata](evidence/2026-12-30-aml-firmware/validation.json)
and [checksums](evidence/2026-12-30-aml-firmware/SHA256SUMS) identify the source,
native inputs, captured tables and host observations. No kernel interpreter or
production release path is enabled.

## Capture and result ownership

An explicit `acpi_capture_test` feature requires ACPI and native tests. Both
runners select it through `--acpi-capture-test`; minimal mode rejects that option.
The BSP exporter borrows only the existing immutable catalog, validates the
selected complete tables, then emits DSDT followed by SSDTs in their original
relative order. It runs before secondary startup, using fixed 32-byte chunks
and a stack hex buffer. It neither allocates a table copy nor follows physical
firmware pointers. Complete catalog capture still precedes the heap; diagnostic
export happens later, after the heap and logger are prepared.

The host extractor requires a successful matching native diagnostic, serial and
kernel artifact identities, one complete frame sequence, exact table/chunk order,
lengths, offsets, totals, signatures and checksums. Missing or partial final lines,
repeated frames and malformed later tables reject the capture. All bytes are
validated before output creation, and the fixture manifest is written last.
Physical source addresses remain diagnostic metadata, not mapping authority.
This binds diagnostic provenance; it does not authenticate firmware or hardware.

The probe now copies nested package observations into one fixed result owner
before releasing the interpreter borrow. Aggregate limits are 4096 payload bytes,
1024 nodes and depth eight. Strings preserve an explicit AML-name-path flag;
there are no live interpreter pointers in the result. Unknown types or any
aggregate limit reject without publishing a prefix. Raw name paths still need
namespace context and cannot themselves supply a device owner or admitted route.

Actual q35 input also exposed an error-reporting defect: a missing queried object
was labelled `engine-error` before its more precise status could be retained.
The adapter now preserves `not-found` and the engine status separately from
denied I/O or malformed AML. It does not substitute zero for absent `_SEG`/`_BBN`.
Peak/retained allocation counts make the independent byte/count limits observable.

## Executed qualification

Five native runs use QEMU 11.2.0, four CPUs, 512 MiB and no network. Capture runs
retain the ordinary selected regressions: Arm passes 17/0/0 and Intel/AMD each
pass 15/0/0. Both minimal images reach `BOOT COMPLETE`, local storage ready and
services submitted. Their archived ELF/serial inspection confirms the capture
marker is absent. All native kernels pass assembly-permission checks; bundled
Arm services use the required build script.

| Profile | Kernel SHA-256 | Captured DSDT identity |
| --- | --- | --- |
| Arm capture | `989e715d6517e93ecdda906ed4e8d24367e2c6c7558387f38561c639d29941bf` | 5457 bytes; `53402ab9ca687bc8a38b96f9ce5011c09377267ba3b5e7f1ce0d3e7d5430c0c8` |
| Intel capture | `3b53aa9d5401108354e0dc27c7fd19a1cba7929f67144b6eca5bff1b0fc0f77b` | 8734 bytes; `aecbba29899cf985454f5269ff93da9a40d3e50ac5e15b2f01bcf418e35b778c` |
| AMD capture | Same x86 kernel | 8751 bytes; `e734005cadbbcb2d7c2b1cf861b1296f5cb27ebc3b2876e8143b4c6bdfa7de8a` |
| Arm minimal | `3ed4134ab18ad29325ebbea65fdb5f3039b042386141ab45ad2156038d817afc` | Exporter excluded. |
| x86 minimal | `3d13ccd9ea294c972d709c9622893fb7c4ea8456a18ed6ff8aa5193e24d029d4` | Exporter excluded. |

These machine descriptions contain one DSDT and no SSDTs. Ordered SSDT behavior
has synthetic coverage; it is not represented as a native multi-SSDT result.
All profiles use public development trust. Guest bounds were chosen beforehand:
180 seconds for capture/regression runs and 120 seconds for minimal boots.

Thirty-one host checks use these captured inputs under the unchanged
hardware-denied profile: nineteen return observations and twelve confirm expected
rejections. Arm's eleven queries return root IDs, UID/segment/bus zero, root
resources, 128 four-field raw `_PRT` rows and four link buffers. Each x86 profile
returns four identity/resource observations; `_SEG`/`_BBN` are absent (status 6),
`_PRT` reaches exactly 4096 live allocations, two link queries reject PCI access
and HPET status rejects memory access. No rejected case publishes a partial value.

The x86 routing failure is preserved separately from the later rejection check.
The Intel/AMD cases had reached 10,890/10,891 cumulative allocations, below the
independent 100,000 cap, identifying the live-count ceiling as the rejecting
dimension. The default
4 MiB byte allowance and all count/time limits are unchanged. This establishes
safe rejection at this bound, not successful x86 routing support. Raising a
ceiling alone would not qualify the complete namespace/return-copy lifetime or
native storage admission.

The final sanitized synthetic campaign passes 42 cases and six mutation controls.
New cases cover nested packages, shared payload/node/depth limits and missing
objects. Fourteen catalog/exporter tests include eleven existing catalog/root
checks and three exporter checks. Three extractor tests cover every truncated
prefix, malformed order/bytes and failed boot/artifact identity. Ten boot-profile
and four probe-source/launcher tests pass. Strict Arm/x86 capture-profile Clippy,
workspace formatting, diff checks and two manual cross-reference passes pass.
The complete host suite, native TPM handoff and optional trace profile are not
rerun or newly qualified.

## Separate failures and remaining work

The first extractor test found acceptance of a complete-looking final marker
without its trailing newline; that truncated-line case now rejects. An initial
real-firmware matrix recorded missing-object status 6 under the wrong generic
reason. The corrected classification then exposed the genuine x86 routing
live-count rejection. Original diagnostics, partial observations and passing
repeats are preserved separately; intermediate source snapshots are not all
available. Later host-only changes did not alter kernel or boot-runner code
used by the native captures.

The raw routing queries use firmware defaults. No `_PIC`, `_INI` or `_REG`
initialization is requested, and each query has a fresh interpreter worker.
These observations therefore do not select a native interrupt mode, bind
relative source names to owned devices, program links, validate a complete
`_CRS`/`_PRT` policy or establish wired interrupt delivery. Native routing and
resource admission remain open, particularly the x86 count-bound failure.

Next integration must resolve authenticated pre-key bootstrap placement, retain
one complete interpreter/evaluation owner, fund complete namespace/result overlap
and qualify a scoped region broker plus device/resource parser. The kernel's
captured table owner must feed that component directly; diagnostic serialization
and synthetic FADT headers are not alternative boot authority. TPM key release
cannot depend on an interpreter available only after that same release.

SBSA firmware is still unavailable in the local firmware directories. No SBSA,
physical platform, VMware, native Arm TPM custody, general power method, FACS/global
lock or concurrent interpreter claim is made. Earlier unresolved timing/cleanup
incidents and the optional trace Clippy blocker remain in the security ledger.

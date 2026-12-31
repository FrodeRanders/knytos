# Restricted AML bootstrap placement

The selected placement is a signed, isolated EL0 bootstrap domain embedded in
the authenticated kernel image. It receives public firmware input and a private
result channel. It receives no recipient key, management profile, name-service
connection, deployment authority or hardware grants. The interpreter is not
linked into the kernel. Native placement is not implemented yet; the
[freestanding build gate](../../tools/aml-native/README.md) qualifies only the C
core's target, dependency and object boundary.

## Why ordinary service launch cannot provide the early phase

The [current admission preparation](../../crates/catten/src/service/admission.rs)
already owns a recipient key before AP/service startup. The x86
[handoff fixture](../../crates/catten/src/service/admission/boot_handoff.rs)
also reads the TPM and opens management input in that early phase. Those paths
use public development material and are not a production custody design.
The scheduler-owned [steady-state launcher](../../crates/catten/src/service/launch.rs)
consumes that preparation later. Adding discovery there would retain the cycle
when TPM resource discovery itself needs AML.

The public bootstrap worker must therefore precede both recipient acquisition
and the ordinary service graph. Its executable must be available without the
object store, storage credentials, encrypted profiles, grant-controller lookup
or network services. Embedding the signed image makes its bytes part of the
protected kernel selection; independent artifact acquisition cannot introduce a
pre-key storage or authentication dependency.

Bootstrap image authentication must also precede any TPM-dependent policy lookup.
Use the authenticated boot image and a pinned public bootstrap-image verifier,
with an explicit signed ELF check. A key obtained only after reading protected
TPM state cannot authenticate the worker needed to discover that TPM. An
unverified module, manifest key, successful AML result or measurement alone cannot
supply this bootstrap authority. The ordinary operational artifact role remains
a later policy decision. Production still requires authenticated boot/verifier
rollback protection; the current build remains disabled for production.

## Required phase boundary

```mermaid
flowchart TD
    A[Authenticated boot image and pinned public bootstrap verifier] --> B[Signed isolated EL0 bootstrap]
    C[Immutable captured AML tables] --> B
    B --> D[Validate complete descriptions and confirm worker retirement]
    E[Captured platform limits and native device ownership] --> D
    D --> F[Verify installed state and obtain node custody]
    F --> G[Open management resources and publish operational trust]
```

Separate the current combined preparation into a public boot selection and a
later custody owner. The public selection authenticates the exact bootstrap
image, captured input identity and selected platform profile. The later owner
binds the installed-state/PCR decision and recipient identity to that same boot
selection. Preserve the existing one-shot publication and erasing ownership;
neither missing custody nor failed discovery permits a development fallback.
The production boot guard must not pass plaintext recipient material ahead of
this boundary.

Minimal execution infrastructure must exist before the worker runs: admitted
memory/roots, exception entry, a scheduled boot context, a captured clock/timer
and interrupt profile, and exact-domain retirement. This does not require the
ordinary device/service graph. Platforms needing AML before additional device
initialization must defer that initialization; an unsupported early profile
cannot borrow a board default or run AML with the BSP's authority.

## Complete ownership and authority

One parent transaction must retain the authenticated launch identity, exact
root generation, input memory, query phase, original charges and the accepted
worker's retirement owner. Input transfer uses the existing owned memory/profile
boundary and keeps borrowed tables alive through completion or confirmed
cancellation. Launch-owned capabilities remain borrowed. A scalar ASID, artifact
name or snapshot path cannot reconstruct cleanup or retirement authority.

The input capsule comes from the kernel's immutable captured DSDT and ordered
SSDTs. The adapter may map only registered synthetic input spans during table
pinning, then closes that phase. Firmware addresses are descriptions, not map
permissions. The first worker profile denies MMIO, ports, PCI configuration,
firmware requests, waits, sleeps, interrupts and asynchronous execution. No key
or device broker exists inside it. The [restricted C callback candidate](../../tools/aml-native/adapter.md) resolves
all 52 imported callback/hook obligations with fixed private storage and denial.
Its sanitized host tests and two-target links do not establish native clock,
input protection, single-thread launch or image/stack retirement contracts.

The worker's output remains untrusted even when its image authenticates. The
parent verifies source domain/generation and one evaluation identity, checks the
complete bounded result and reconciles descriptions with captured static tables
and platform limits. Device preparation retains the real mapping/IRQ/DMA owner.
Namespace names and IDs cannot establish platform classification, device class,
safe reset or a retirement principal. No resource grant is published from an
earlier valid prefix.

The existing host budgets are evaluation candidates, not native reservations.
Qualify actual allocator overhead, C stack/call chains, recursion, callback
pointer/layout contracts and persistent engine state. Use one monotonic deadline
and actual completion/readiness sources; parent timeout is neither cancellation
nor permission to retry AML. On failure retain the complete accepted owner,
fence dependent admission and keep custody unavailable. Worker termination must
complete the existing exact-root/borrow/stack retirement proofs before release.

## Remaining implementation gates

1. Split early public selection from recipient/management preparation on both
   architectures, preserving fixture and failure-path qualification.
2. Integrate and qualify the restricted callback candidate against the native
   single-thread, immutable-input and clock profile, using existing owned runtime
   boundaries and complete admission. Qualify any Rust/C layout bridge and the
   actual stack/callback bounds; preserve policy hooks and all hardware denial.
3. Build/sign the public embedded worker, define bounded input/result framing and
   launch it through a dedicated private bootstrap path. It must not depend on
   ordinary registry or custody services.
4. Qualify native execution, malformed input, budget/stack exhaustion, parent
   cancellation, worker fault and stale/replayed results. Exercise returned-input
   cleanup and exact retirement on success and all failure phases.
5. Add platform-specific TPM/resource reconciliation and the retained native
   controller owner before enabling any key-release dependency. Then qualify the
   protected installation/measurement/custody transaction itself.

The [namespace contract](../reference/acpi-namespace.md),
[boot installation](../reference/boot-installation.md) and
[security status](../reference/security-remediation.md) retain the acceptance
gates. Cross-compilation, host namespace observations and a signed binary do not
close native execution, physical platform or production trust qualification.

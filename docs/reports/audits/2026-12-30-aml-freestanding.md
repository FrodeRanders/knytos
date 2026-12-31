# Freestanding AML core and pre-key placement checkpoint

Date: 2026-12-30. Base commit: `d0fc79ab702b99876be76ddee42f2f8fe72dd0c5`,
with the uncommitted captured-resource, routing and same-worker namespace work.
Exact runner, policy, probe and engine-input identities are recorded in the
[accepted manifest](evidence/2026-12-30-aml-freestanding/final/results.json).
The [evidence index](evidence/2026-12-30-aml-freestanding/README.md) and
[checksums](evidence/2026-12-30-aml-freestanding/SHA256SUMS) cover retained captures.

## Result and scope

The complete 18-unit pinned, patched uACPI core compiles and relocatably links
for AArch64 and x86-64 ELF64 without a host frontend or callback implementation.
Both targets pass the closed header/import boundary, engine-entry section and
static-frame checks. All 14 discriminating controls reject as expected.
No engine code, native guest or boot path executes in this qualification.
No kernel dependency, native FFI adapter, signed worker or key-order change is
introduced. Production trust remains disabled.

The source is uACPI revision `7b85651fb9c0d3f7c8a6c060a1788ce62ed56eaa`,
Git archive SHA-256
`6668e4b98e151ef1684843f4a4c483bc5be293c7d156babe5079886a3c732743`,
with the existing reviewed host policy/cleanup patch and shared hook header.
The runner materializes that archive from the local source object; it does not
fetch dependencies or consume checkout edits.

## Build boundary

The compiler was Apple Clang 21.0.0 (`clang-2100.5.3.3`); LLVM object tools were
22.1.8. The repository-pinned Rust linker reported LLD 23.1.5, LLVM-project
`0a5579eb649d3634a9c30ac873300cc2944fa070`. Full version strings and each compile
command are retained in the manifest. Reproduction instructions and the import
policy are in [the native-core build guide](../../../tools/aml-native/README.md).

Both configurations use C17, warnings as errors, freestanding built-in string
helpers, reduced hardware, external MMIO callbacks, no dynamic runtime and
compiler stack-usage records. Method depth defaults to 16 and loop timeout to
one second; these are not a native cumulative-budget proof. Arm disables outline
atomics; x86 disables the red zone and AVX. Header dependencies admit only pinned
engine input, the policy interface and selected compiler built-in headers.
Engine source/header hashes match before and after compilation.

| Target | Units | Required strong imports | Required function exports | Static records | Largest frame |
| --- | ---: | ---: | ---: | ---: | ---: |
| `aarch64-none-elf` | 18 | 52 | 8 | 665 | 400 bytes |
| `x86_64-none-elf` | 18 | 52 | 8 | 443 | 344 bytes |

All observed frame records are static. The largest frame in both builds belongs
to `uacpi_log`, reported at `uacpi/source/stdlib.c:706`. The audit's per-function
ceiling is 16 KiB. These figures do not bound call chains, recursion, callback
stack use or an actual domain's peak stack. Native stack limits and guards still
need execution qualification.

The 52 imports include policy hooks, allocation, immutable-input mapping, clock,
serialized-runtime operations and callbacks that must deny hardware, waits and
asynchronous execution in the first profile. Their symbol presence supplies no
callback implementation, ABI/layout proof or hardware authority. No optional
compiler memory intrinsic was imported in these builds.

| Artifact | SHA-256 |
| --- | --- |
| Arm combined relocatable core | `38b68dc1f0b1d7fe23eb1d5f254c03bc6e7954e81e9de94faac66c717cccf1e3` |
| Arm accepted archive | `ca32d661ad10318bc520a8070c323de7b5fb0cdca07c9b08f22e9cd642349777` |
| x86 combined relocatable core | `ead44f56d94f1352148dfc51a3799651856ba1290b1f4742597bbb9ae80a9acc` |
| x86 accepted archive | `732ab7ffa073354aa97e5a3f486398b5694977cd3953d3c0ee49798d8f6b340b` |

The accepted archive name is `libknytos-uacpi.a`; it is still an intermediate
compiler artifact. Final signed ELF load segments, native adapter behavior and
bootstrap authentication require separate checks. Exact commands contain local
absolute paths; archive identities are those of this captured build, not a claim
of reproducibility across compilers or directory layouts.

## Rejection controls

Each control runs on both architectures. Controls are compiler/object mutations;
none executes potentially unsafe engine code.

| Control | Required rejection |
| --- | --- |
| Tables-only/barebones configuration | `missing-callback-or-hook` |
| Built-in MMIO instead of external callbacks | `missing-callback-or-hook` |
| Extra `dlopen` host dependency | `unexpected-import` |
| Variable-length C stack allocation | `dynamic-stack` |
| Header outside the admitted dependency roots | `unapproved-header` |
| Weak checkpoint symbol | `weak-callback-or-hook` |
| Writable executable section containing `uacpi_eval` | `writable-executable` |

Earlier passing eight- and ten-control checkpoints remain separate in the
evidence. The first writable-code control failed to discriminate: it targeted
`.text.uacpi_eval`, while Clang placed the function in
`.text.unlikely.uacpi_eval`. `llvm-objcopy` silently left the missing section
unchanged, and the audit accepted that unchanged object. The preserved failed
manifest has `passed: false`; base/mutated ELF facts and mutation command remain
available. The final control locates the actual exported function's section and
both targets reject the real writable-code mutation. This was a control-targeting
defect, not observed acceptance of writable executable engine code.

An earlier tool-location preflight assumed Clang and `ld.lld` existed beside the
LLVM object tools; neither path existed. It failed before C compilation. The
empty compile log and later Apple-Clang build are preserved. The original terminal
exception was not captured as a file; that evidence limitation remains explicit.

## Boot architecture finding and remaining work

Current BSP `initialize_boot_policy()` precedes ordinary service startup and its
`PreparedBootTrust` already owns fixture recipient material. The x86 boot-handoff
fixture also reads retained TPM state and opens management input there. Later
scheduler-owned launch consumes this preparation. Adding an AML service only to
that ordinary launcher would therefore leave discovery after recipient handling.
This finding concerns the current public fixtures and the future production
ordering design; it does not establish a deployed production key exposure.

The selected [bootstrap architecture](../../architecture/acpi-bootstrap.md) is a
signed isolated EL0 domain embedded in the authenticated kernel image, using an
independent pinned public verifier. It receives public captured firmware input
and no keys, ordinary service dependencies or hardware grants. Authentication
cannot depend on the operational artifact key whose own selection needs TPM
discovery. Public selection, restricted evaluation, complete result validation
and confirmed worker retirement must precede protected custody and management
publication. This phase split is documented and remains unimplemented.

Next gates are the complete native callback/FFI adapter, admitted execution and
stack bounds, bounded input/result framing, signed embedded worker and private
early launch, cancellation/fault/stale-result qualification, exact retirement,
and platform-specific TPM reconciliation before custody. Existing q35 allocation
rejection, general operation-region brokerage, native FIFO/Arm CRB, SBSA and
physical platform qualification remain open. No existing security finding or
cleanup owner-family disposition is closed by this compile-only checkpoint.

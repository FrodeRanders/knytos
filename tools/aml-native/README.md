# Freestanding AML core qualification

`scripts/build-aml-freestanding.py` compiles the complete pinned, patched uACPI
core for AArch64 and x86-64 ELF64. It executes no engine code, installs no callback
adapter and creates no signed worker or kernel dependency. The selected native
[bootstrap placement](../../docs/architecture/acpi-bootstrap.md) is a separate
implementation gate.

Use the same local source object as the [host probe](../aml-probe/README.md).
The Git archive digest is verified before extraction, and the same reviewed
policy/cleanup patch applies. Checkout edits cannot enter the build. No source,
compiler or SDK is fetched automatically. The source pin and MIT notice remain
in the host-probe inputs and pinned archive.

```sh
python3 -B scripts/build-aml-freestanding.py \
  --llvm-bin /path/to/llvm/bin --output target/aml-freestanding --controls
```

Clang, `llvm-ar` and `llvm-readobj` are required; controls also use `llvm-objcopy`.
`--clang` can select an explicit compiler. The ELF linker defaults to `rust-lld`
in the repository's pinned Rust toolchain, or accepts an explicit `--lld`.
Every tool version and compile command is recorded. Failed/partial runs retain
their own output directory and cannot publish a passing manifest.

## Closed build boundary

Both targets compile all 18 C units without a host sysroot, with warnings denied,
freestanding/static code, built-in string helpers, externally mediated MMIO,
reduced hardware and a 16-frame/one-second engine default. Runtime cumulative
budgets still require the native adapter. AArch64 disables outline atomics; x86
uses the ordinary baseline without AVX or a red zone. No host qualification
frontend or POSIX adapter is linked.

Compiler dependency files admit only the pinned engine tree, shared policy-hook
header and the selected compiler's built-in headers. Their bytes are hashed;
unexpected headers reject, and engine source/header changes during compilation
reject. The combined relocatable ELF must have the selected machine/class/byte
order, executable read-only engine entry points, no writable-executable sections
and no dynamic-runtime/constructor sections. These are object checks, not final
signed-image load-segment qualification.

[`imports.json`](imports.json) specifies 52 required strong callback/hook imports
and eight required engine exports. Unknown imports and weak/missing callbacks
reject. Four optional compiler memory intrinsics are explicitly listed; they
would need an admitted freestanding runtime implementation, not a host libc.
All 52 obligations are currently present on both targets. Group names in the
inventory describe future adapter policy, not implemented permissions. In
particular, allocator/clock/synchronization and input-mapping callbacks still need
native ownership, phase and failure contracts; hardware/async callbacks must
deny under the first profile. Callback names containing `kernel` do not require
executing this engine in the kernel or permit privileged instructions in EL0.

Compiler stack-usage records must exist, contain only static frames and stay
within the 16 KiB per-function gate. The observed maxima are 400 bytes on Arm
and 344 bytes on x86 for the recorded compiler. This does not bound recursion,
call-chain peak, callbacks, stack guards or domain retirement. Qualify the actual
signed stack limit before native execution.

Each accepted profile publishes `libknytos-uacpi.a` only after audit. A rejected
profile retains `rejected-uacpi.a`; interrupted preparation can retain
`candidate.a`. The top-level `passed` field and per-profile verdict remain
required. Controls and arbitrary archives under the output tree are not eligible
bootstrap images. All are intermediate compiler artifacts.

## Discriminating controls

On each architecture, controls require rejection of a tables-only build,
built-in MMIO, an unexpected host dependency, dynamic C stack allocation,
an unapproved header, a weak policy hook and writable executable engine code.
The permission mutation selects the actual section containing `uacpi_eval`,
including compiler-generated cold-section names. No control artifact executes.

The [freestanding checkpoint](../../docs/reports/audits/2026-12-30-aml-freestanding.md)
records exact core/archive identities, source and compiler-header closure,
the 14 controls and preflight limits. Native adapter integration, signed launch, key ordering
and operational/production admission remain separate integration gates.

## Restricted callback candidate

The [private-image callback adapter](adapter.md) now implements the pinned C
surface with fixed storage, input-phase closure, a sticky failure fence and
hardware denial. Its separate runner cross-links both targets and executes 65
sanitized host cases plus five mutation controls. The recorded combined objects
have no unresolved imports. Native launch, clock/ownership integration and the
custody phase split remain pending; this does not change the compile-only scope
of `build-aml-freestanding.py`.

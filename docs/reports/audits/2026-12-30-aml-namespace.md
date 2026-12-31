# Same-worker AML namespace observations — 30 December 2026

## Result and scope

The host adapter now resolves `_PRT` link objects through the pinned engine in
the actual query's parent scope, before releasing the result or resetting the
namespace. It copies bounded ancestry, static status/default markers, root/link
identity and their own resource buffers. The captured Arm input yields 128 rows,
four links and six namespace nodes. No fixture-supplied scope or link-name mapping
is needed for those observations.

This is a host description boundary. It adds no native interpreter, signed
bootstrap dependency, hardware grant, interrupt programming or production trust.
The initial query and table loading can execute AML. Subsequent attribute reads
inspect static objects without further AML execution; methods and alias nodes
reject. The process is single-threaded, and snapshot indices are not native
namespace generations or capability principals.

This working-tree checkpoint is based on `d0fc79ab702b99876be76ddee42f2f8fe72dd0c5`.
The [evidence](evidence/2026-12-30-aml-namespace/README.md) contains exact runtime
source identities, build/tool versions, input bytes, observations, diagnostics,
control sources and binary identities. The final namespace binary SHA-256 is
`fe6765c095b5076e3aca18221fb177f30a1633aa25592016affb6bf1498645a3`.

## Ownership and acceptance boundary

The engine finds the exact `_PRT` node and derives its parent from that node.
The returned package and namespace remain live while tagged link objects are
resolved with `uacpi_object_resolve_as_aml_namepath`. This preserves upward search
for a single NameSeg, explicit parent prefixes, absolute paths and local shadowing.
Ordinary lookup is not substituted for AML package-reference resolution.

The static phase walks every ancestor to the root. Device nodes require present,
enabled and functioning status under this conservative profile. Only an absent
`_STA` gets the recorded ACPI `0x0F` default. Malformed/reserved status, disabled
devices, methods and alias nodes reject. Root identity must be `PNP0A08` or
`PNP0A03`; link identity `PNP0C0F`, as a static string or compressed EISA integer.
Static `_CRS` buffers come from those same nodes, rather than a later path lookup.
Scope-only namespace nodes are distinguished from devices.

Private node pointers remain inside the host owner and are cleared before reset.
Only copied paths, values and snapshot indices print, after successful engine
disposal. Every failure suppresses the complete query and namespace observation.
Rejected workers retain uncertain engine RAM until process exit, as in the
existing probe; this is not a physical cancellation or cleanup receipt.

Graph limits are 64 nodes, 32 links, 128 rows, depth eight, 64 bytes per canonical
path and 512 metadata steps. Depth is checked against the complete parent chain,
including cached ancestors. Paths/attribute payloads share the existing 4096-byte
owner; copied attribute objects share its 1024-node limit. The original 100,000
dispatch checkpoints, 250 ms observed deadline, 16 method frames, 4 MiB live
requested/header bytes, 4096 live and 100,000 cumulative allocations remain.
No phase restarts the budget. The independent three-second worker bound remains;
neither bound proves a hard limit on one C operation or safe native interruption.

## Executed qualification

The final ASan/UBSan campaign passes 23 synthetic cases, three captured-firmware
checks and four controls. Seven synthetic cases return observations; sixteen
confirm rejection of disabled ancestry, unsupported identity/type, methods,
aliases, malformed sources, graph capacity, shared payload exhaustion and depth
overflow through a cached ancestor. A depth-eight graph succeeds. Parent-relative,
absolute and upward references resolve correctly; a shadowed name resolves to
the actual nearer device and its distinct resources.

| Captured profile | DSDT SHA-256 | New host observation |
| --- | --- | --- |
| Arm | `53402ab9ca687bc8a38b96f9ce5011c09377267ba3b5e7f1ce0d3e7d5430c0c8` | 128 rows, four static links, six ancestry nodes and 262 metadata steps. Peak 3331 live allocations / 156864 requested/header bytes; 2041 dispatch checkpoints. Successful disposal leaves zero live bytes/allocations and no denied access. |
| Intel q35 | `aecbba29899cf985454f5269ff93da9a40d3e50ac5e15b2f01bcf418e35b778c` | Expected rejection at 4096 live allocations before a namespace result. No package or graph is published. |
| AMD q35 | `e734005cadbbcb2d7c2b1cf861b1296f5cb27ebc3b2876e8143b4c6bdfa7de8a` | Same live-count rejection, without a package or graph. |

These are new host evaluations of previously captured native table bytes, not
new guest boots. The [firmware checkpoint](2026-12-30-aml-firmware.md) retains
their original native capture and boot qualification. Arm's absent device
statuses carry explicit default markers; the neutral `_SB_` scope is not
reported as a device. The link buffers retain their observed high/level,
exclusive flags, without replacement by assumed PCI settings.

Three unsafe controls independently bypass ancestor status, link identity and
the absolute-depth check. Each admits the corresponding bad observation. The
ordinary-lookup control instead rejects the valid upward-reference case,
demonstrating the required namespace-search semantics. Control outputs remain
separate from qualified results.

Eight accepted same-worker snapshots pass through the production Rust resource
and routing parsers using actual copied scope and link indices. The combined
parser campaign passes 36 tests and four existing unsafe controls. The ordinary
sanitized AML campaign also passes all 42 cases and six controls. Four host
source/launcher tests pass. Runtime source hashes match the final namespace
manifest and the Rust source identities in `validation.json`.

## Preserved preflights and limitations

Two failed compiler preflights remain separate from passing campaigns. The first
synthetic parent lacked the `_HID`/`_ADR` required by iasl. The second reached
iasl's reserved-`_PRT` rejection of a deliberately malformed literal Source.
The final malformed-source fixtures compile under `RTPK`, replace that one name
with `_PRT`, and recompute the SDT checksum, with the transformation and exact
ASL/AML identities recorded. These are fixture-construction failures, not native
boot or runtime failures. An earlier passing 21-case campaign is retained
separately from the expanded depth qualification.

Static inspection is not general device enumeration. Method-valued attributes,
notifications, `_PIC`/`_INI`/`_REG`, link reprogramming, concurrent namespace
mutation, native owner/generation provenance, cancellation and pre-key placement
remain unqualified. Root/bridge identity, `_CID`/`_UID`/`_ADR`, bus windows,
swizzling, aliases across resources, electrical compatibility and controller
ranges still need complete platform reconciliation before IRQ admission.
Hardware/operation-region callbacks remain denied. q35's live-allocation failure,
SBSA/physical qualification and all production trust/custody gates remain open.

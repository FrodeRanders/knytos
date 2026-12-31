# ACPI PCI interrupt-route descriptions

[`environment/acpi/routing.rs`](../../crates/catten/src/environment/acpi/routing.rs)
decodes a complete copied `_PRT` package into fixed owned descriptions. It
allocates no heap storage, executes no AML and creates no interrupt authority.
It has no native interpreter, boot or driver caller. The
[namespace contract](acpi-namespace.md) retains those integration gates.

## Accepted package and context

The field meanings follow [ACPI 6.6 section 6.2.13](https://uefi.org/specs/ACPI/6.6/06_Device_Configuration.html#prt-pci-routing-table).
The root is a package of at most 128 rows, each an exact four-element package.
All rows must succeed before the result becomes observable. An error identifies
the rejecting row, or the root/context boundary. Duplicate device/pin pairs
reject, including identical repetitions; there is no first/last-wins policy.

| Field | Accepted value | Preserved meaning |
| --- | --- | --- |
| Address | Integer fitting a DWORD, device 0–31, function exactly `0xFFFF` | Device number; each entry covers all its functions |
| Pin | Integer 0–3 | ACPI INTA–INTD, without converting to PCI's one-based register encoding |
| Source | Integer exactly zero, or a string explicitly tagged by the engine as an AML name path | Direct GSI versus unresolved link reference; ordinary strings, buffers and nonzero integers reject |
| Source Index | Integer fitting a DWORD | Direct GSI when Source is zero; otherwise the link's zero-based resource-descriptor ordinal |

The borrowed `Value` view is interpreter-independent and refers only to the
complete copied observation during parsing. Output copies all names and context;
no borrow or engine object pointer escapes. Adapters must preserve the engine's
name-path tag and actual originating namespace scope. A caller-supplied path or
Boolean does not authenticate a device. Native provenance is not established by
the current host adapters. An opt-in [same-worker namespace observation](../../tools/aml-probe/README.md#same-worker-namespace-observations)
now supplies engine-resolved context and static link/ancestor/resource provenance
before reset; it remains a host-only description boundary.

The scope must be an absolute canonical external path. Link paths retain their
absolute, relative or parent-relative prefix. Paths use uppercase/underscore-led
four-character NameSegs separated by dots, with a final NUL and no embedded NUL.
Each path, including the scope, is bounded to 64 bytes; link paths share a
4096-byte aggregate allowance and at most eight parent prefixes. Explicit parent
traversal above the supplied scope rejects. Root alone is allowed only as scope.
These are normalized external engine paths, not raw AML NameString encodings.
No shortening, case conversion, path concatenation or namespace search occurs.

## Link descriptor selection

The [current-resource parser](acpi-resources.md) retains one description for
every accepted non-EndTag descriptor. `Resources::descriptor` uses that ordinal.
`Source::select_link_descriptor` checks the exact selected entry: an address
descriptor, missing index or direct-GSI source rejects. It never counts only
interrupt descriptors or chooses the first available interrupt. Selected
interrupts retain ISA-versus-GSI identity, trigger, polarity, sharing and wake
flags. No electrical flags are invented for a direct GSI.

Selection from a supplied resource value does not establish that it belongs to
the referenced link. Native use still requires resolution in the retained
namespace generation, enabled parent/device state, link identity and actual
`_CRS` provenance. Then reconcile the PCI bus/bridge topology, swizzling, resource
aliases and GSI/controller range before admitting an IRQ. `_PIC`, `_INI`, `_REG`,
link reprogramming and lifecycle ownership remain separate qualifications.

## Host qualification

Run `python3 -B scripts/tests/test-acpi-routing.py`. With warnings denied and
overflow checks enabled, it runs 28 tests: 12 routing groups, the existing 15
resource-parser groups, and one captured-firmware case covering all 128 Arm rows
and four static link buffers from the [firmware checkpoint](../reports/audits/2026-12-30-aml-firmware.md).
The known query scope and link associations are fixture inputs, not evidence of
native namespace resolution. The fixture retains the observed high/level,
exclusive link flags rather than substituting assumed PCI settings.

Four unsafe controls check rejection of nonzero direct-source integers,
untagged source strings, duplicate routes and interrupt-only descriptor indexing.
Tests also cover complete package/type checks, narrowing, path framing and
limits, late failure, distinct bounds and copied output lifetime. CI runs both
resource and routing suites.

Intel/AMD captured `_PRT` evaluations remain rejected at the existing 4096 live
allocation cap. The test checks those recorded rejections without substituting a
package or rerunning the interpreter. This campaign executes no fresh native
boot or AML evaluation, programs no interrupt controller and admits no route.

Passing `--namespace RESULTS.json` also checks the eight accepted same-worker
snapshots from the [namespace campaign](../reports/audits/2026-12-30-aml-namespace.md).
The resulting 36 parser tests use actual copied scope and link indices, including
upward, absolute, parent-relative and shadowed names, instead of fixture-only
link associations. Four parser controls remain required. These observations
still establish neither native namespace generation ownership nor IRQ admission.

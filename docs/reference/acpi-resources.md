# ACPI current-resource descriptions

[`environment/acpi/resources.rs`](../../crates/catten/src/environment/acpi/resources.rs)
parses a complete `_CRS` buffer into a fixed owning value. This is a description
boundary, not device admission. It executes no AML, accesses no hardware and
creates no capabilities. The [namespace contract](acpi-namespace.md) retains
interpreter placement, hierarchical enumeration, operation-region authority and
native integration requirements.

## First supported profile

The wire formats follow [ACPI 6.6 section 6.4](https://uefi.org/specs/ACPI/6.6/06_Device_Configuration.html).
The parser accepts at most 4096 input bytes and 64 resource descriptions, without
heap allocation. It returns an owner only after the entire buffer succeeds.
An error retains the rejecting descriptor's byte offset and a typed reason.
There is no callback or iterator over a partially validated prefix.

| Descriptor | Accepted configuration | Preserved description |
| --- | --- | --- |
| Word/DWord/QWord address space | Fixed minimum and maximum, positive decode, zero granularity, complete nonempty window, no resource-source tail | Width, producer/consumer role, resource kind, secondary-side extent, translation offset and checked translated extent |
| Memory address window | Ordinary memory with write bit and the four encoded memory hints | Write permission and the original hint, including deprecated cacheable/write-combining encodings |
| I/O address window | Entire-range, static, dense I/O without type conversion | I/O identity and both extents; no inference of port versus mapped access |
| Bus-number window | Bus numbers 0–255 and no translation | Complete bus extent; segment and root identity remain separate |
| Fixed Memory32 | Write flag zero or one and complete nonempty 32-bit extent | Read/write flag; cache policy remains unspecified |
| Small I/O | Decode16, equal minimum/maximum base, supported alignment and complete 16-bit extent | Fixed consumer I/O range |
| Small IRQ | Exactly one mask bit; default high/edge or explicit high/edge or low/level | ISA number, trigger, polarity, sharing and wake flag |
| Extended interrupt | Exactly one consumer interrupt, no resource-source tail | GSI, trigger, polarity, sharing and wake flag |
| EndTag | Exactly one final tag with no trailing bytes | A nonzero checksum must validate the whole template; zero explicitly means no supplied checksum |

All other descriptors reject the entire template. This includes dependent
alternatives, vendor payloads, Generic Register, GPIO/serial resources, extended
address-space descriptors, DMA, 10-bit I/O aliases, variable ranges and unresolved
resource-source paths. Unsupported is distinct from malformed geometry and
capacity exhaustion. No alternative is selected by taking its first entry.

The parser rejects overlapping secondary-side or translated extents within the
same declared address space, regardless of memory hint or producer/consumer
role. Duplicate interrupts within the same numbering scheme also reject.
This conservative profile does not resolve ISA-to-GSI aliases, cross-device
overlaps, bridge containment, type-converting translations or platform address
limits. Those require captured topology and the eventual device admission owner.

Firmware memory hints are not CPU cache attributes. The parser does not infer a
physical mapping from an I/O translation, infer a TPM transport from an address,
or establish enabled device/parent state. Driver preparation still needs the
complete namespace identity, authoritative static-table reconciliation, register
geometry, access width, cache policy, IRQ topology and ownership/teardown proof.

## Qualification and remaining integration

Run `python3 -B scripts/tests/test-acpi-resources.py`. It compiles the production
Rust module with warnings denied and overflow checks enabled. The 22 tests
include seven buffers from the published [firmware checkpoint](../reports/audits/2026-12-30-aml-firmware.md):
Arm and Intel/AMD root resources and four Arm link resources. They check expected
typed results and every truncated prefix. The x86 buffers are identical, but
remain separate captured-profile cases. Synthetic checks cover limits,
checksum/EndTag framing, flags, alternatives, arithmetic overflow, conflicts,
unknown tags and deterministic malformed-input samples. Three unsafe controls
confirm that skipping unsupported descriptors, ignoring conflicts or accepting
trailing bytes fails the corresponding public-API tests.

These are host parser checks on previously captured AML results. They are not
fresh native boots, an exhaustive fuzzing result or a native interpreter/device
qualification. The parser is available in the ACPI module but has no boot or
driver caller yet. The [bounded `_PRT` decoder](acpi-routing.md) now checks complete
copied packages and exact descriptor-ordinal selection in host tests. Remaining
work includes namespace-context resolution, enabled parent/device enumeration,
native engine ownership and pre-key placement, and platform-specific admission.
The existing q35 interpreter allocation-cap rejection remains unresolved.

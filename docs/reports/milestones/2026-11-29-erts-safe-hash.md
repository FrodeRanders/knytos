# Native ERTS registry hash and structured C logging

Based on `78aabb90` plus the source identities in the
[manifest](../../plans/evidence/erts-safe-hash/summary.json), 2026-11-29.
The unfiltered native SMP campaign passes **133 signed fixtures and three
negative controls**, including all six new registry cases. Eight provider
omission controls pass; the full check-I/O provider remains open.

The whole common `safe_hash.c` module now executes on the real native global
allocator and mutex backend. This is the registry primitive used by common
check-I/O's non-contiguous event path. It does not initialize that I/O backend
or supply descriptor readiness, driver dispatch or a pollset. The native early
startup prefix still stops after errno initialization.

The C ABI also supplies allocation-free `knytos_log_event`, using the Rust
front end's checked log ID, severity and UTF-8-safe truncation. Ordinary C and
the native registry workers emit structured console text. Captured generation,
log subscription, local files and OTLP Logs export remain separate work.

Read-only disk inspection verifies all **160 object payloads**, disjoint
allocations and the exact reachable allocation bitmap on the explicitly selected
32 MiB disk, with **1746 free blocks**. The object-store extent-selection
correction continues to support the combined cohort without a split run.

## Registry contract and execution

`--native-safe-hash` requires the existing `--native-errno` chain. The real
common initializer accepts caller-owned zeroed table storage, a retained name
and callbacks. Native startup identity is checked before mutable table state;
the real allocator prefix must be ready. Validate the driver-event allocation
type, all callbacks, a nonempty name of at most 48 bytes and initial size
16..1024 before mutation. An explicit native phase fences the single attempt.
Common code rounds the size, allocates the actual vector and prepares sixteen
real mutexes before setting the ready phase.

The native vector bound is 1024 slots. Common rehash executes normally below
that bound, allocating a replacement before locking all stripes and publishing
the replacement. Old vector disposal follows stripe unlock. Rehash rejection
at the bound occurs before the next vector allocation or signed doubling;
the accepted insertion and acquired rehash lease remain owned through terminal
abort. This is terminal retention, not rollback, rejection of an unstarted
insertion or replay authority.

| Case | Observed boundary |
| --- | --- |
| 202 | Sixteen mutexes; two workers insert 512 distinct and 128 shared keys, observe canonical pointers, trigger real growth from 16 to 1024 slots and join exactly; quiescent statistics/enumeration find 640 entries, then all entries erase/free |
| 203 | Repeated initialization retains the ready header, original vector, locks and entry |
| 204 | Worker initialization rejects before reading mutable phase state; main only joins and kernel abort of the exact domain is observed |
| 205 | Initial size 15 rejects with unchanged zeroed table storage |
| 206 | Injected fourth mutex-constructor `ENOMEM` retains the vector, phase-one header and three prepared mutexes |
| 207 | Entry 1025 is retained at the 1024-slot growth bound; the original vector, all entries/locks, incremented item count and acquired rehash lease remain through `EOVERFLOW` and domain abort |

The terminal fixtures compare byte witnesses of the actual table header and
lock wrappers, retained C block count and destruction/free counters, allowing
only the accepted insertion's item count and rehash-lease changes in case 207.
Snapshot copies are witnesses, never adopted owners or operated-on lock copies.
Failure paths emit one bounded diagnostic, no table-lock destruction, no entry
free and no C finalizer. Constructor injection is a submission rejection, not
an actual mapping failure.

Callbacks in this qualification allocate and free plain typed entry bytes.
An entry returned by lookup is a borrow; the hash mutex is not a lifetime pin.
Both workers finish before main compares shared pointers and erases entries.
Enumeration and exact statistics likewise run under external quiescence.
Concurrent erase behind a lookup, arbitrary resource-bearing driver callbacks,
managed progress and hardware/IRQ contexts are not qualified by this test.

The table/vector/mutex graph has runtime lifetime. Entry erasure occurs after
exact joins; native thread/event drain precedes normal C exit, which disposes
retained plain backing through the existing C allocation owner. The sixteen
table mutexes are not explicitly destroyed. No generic table-stop API, TSD
retirement, managed grace period or physical-release proof is added. The
existing C18 family records this containing-owner contract. Case 202 reports
`released_blocks=38 remaining_blocks=0 heap_peak=661008 sampled_stack=1664`;
these are C backing disposal and sampled usage witnesses, not physical-domain
retirement receipts.

## Structured C front end

`knytos_log_event` accepts explicit-length borrowed ID/body buffers and a
disjoint writable `uint32_t` truncation flag. IDs use the Rust grammar (1–48
ASCII bytes, leading alphanumeric); bodies are at most 4096 valid UTF-8 bytes,
without controls or Unicode line separators. Null body permits zero length.
Unknown levels, malformed IDs/body and excessive lengths reject without
emission or output mutation. Success commits flag 0 or 1 after the synchronous
console call; the latter marks truncation within the existing 256-byte payload.
Neither status nor flag acknowledges delivery or durability.

The `KNYTOS_LOG_EVENT_*` constants are distinct from AtomVM's existing constants,
whose values and interface are unchanged. The C ABI remains version 1 and the
kernel register ABI remains 4: this adds a statically linked C function and
changes no syscall contract. Log ID/severity are application metadata; the
kernel still supplies LP/ASID and monotonic console prefix. No resource owner,
IPC, network operation or log-storage path is introduced.

Case 202 observes two worker DEBUG records, its final INFO record and a marked
truncated Unicode body under `erts.io.registry`, with no non-UTF8 diagnostic or
rejected-message emission. The ordinary C hello/survivor cases observe
`c.hello`. Heap-count checks surround quiescent startup calls only: per-domain
counts cannot isolate a log call while peers allocate or retire. Worker checks
verify flags and records without that attribution mistake. Host tests exercise
all six levels, UTF-8, separators, identifier grammar and exact length bounds.

All **14 C ABI** and **73 runtime** host unit tests pass. Workspace formatting,
Python compilation and the resource-policy selector/counter tests pass. Host
Cargo tests run from outside the repository using its absolute manifest path,
following the existing host-tool convention.

## Capacity, source and link checks

The cohort now has 133 distinct desired deployments, beyond the previous
128-slot profile. The new explicit `deployment_campaign_256.rs` changes only
the policy name and fixed deployment-slot count. Tests compare the complete
policy with those two changes to the default, and exercise its admission
counters and trusted file selector. On the qualified AArch64 layout the
fixed table uses `400 * 256 + 16 = 102416` bytes. Default 64 slots and the
previous 128-slot profile remain unchanged. Other budgets, original sponsorship
and confirmed-retirement requirements are unchanged; this capacity check does
not prove fairness or physical retirement.

The [configure result](../../plans/evidence/erts-safe-hash/configure-result.json)
records OTP 29.1.2 at `d199a49a01a2079afb6f2c5c9ae047cd4555e68d` and picolibc
1.8.12 at `2ae376c6cdf4fef90ca2388ecf7a07457fa63cff`. Preprocessing native
branches away preserves the common hash source/header, init, allocator and
errno sources. Whole common code passes GNU23 / `-Wall -Werror`; the actual
fixture passes C11 / `-Wextra -Werror`. Existing signed-format UBSan checks
and the unpatched rejection control pass as part of this export.

The [unwrapped consumer](../../plans/evidence/erts-safe-hash/consumer.c)
retains real registry init/get and allocator/bootstrap providers. Eight omission
controls reject removal of native adapter, async, errno, safe hash, common init,
ordinary hash, pre-init or CPU providers. No unresolved strong import remains;
only the existing optional weak `getentropy` probe is permitted. See the
[qualification](../../plans/evidence/erts-safe-hash/safe-hash-result.json),
[commands](../../plans/evidence/erts-safe-hash/commands.json) and
[symbols](../../plans/evidence/erts-safe-hash/retained-symbols.txt).

## Development and remaining integration

The initial SDK control compile failed because the new C level names collided
with AtomVM's existing `KNYTOS_LOG_DEBUG/INFO/ERROR` enumerators. The original
[header](../../plans/evidence/erts-safe-hash/failed-c-log-enum.h) and a controlled
[strict compiler reproduction](../../plans/evidence/erts-safe-hash/failed-c-log-enum.txt)
are retained with its command. The original full configure stdout was not
retained. Renaming the new interface's constants resolved the collision without
altering AtomVM values. This failed compilation is separate from the passing
fresh export and campaign.

The focused six-case guest run passed. Review then narrowed its logging heap
check to quiescent startup, because peer worker retirement could otherwise
change the same domain's heap count. No such failure was observed. A fresh
export qualifies the final fixture, and the full campaign uses that source.
Neither boot/case deadlines nor clock policy were extended.

Next check-I/O integration needs an owning native pollset, exact-generation
source registration and notification from real accepted operations. CQ hints
must be observed through the retained pending owner; removing a token does not
cancel an uncertain loan or permit replay. The existing native poll-interrupt
owner and this registry are prerequisites, not substitute descriptor providers.
No Unix or Windows selector is enabled and no dummy closes `erts_init_check_io`.
Full ERTS startup, long-running clock refresh and coordinated halt remain open.

## Reproduction and artifacts

Use fresh output directories without whitespace and clean pinned sources:

```sh
python3 ports/erts/configure.py --native-ethread --native-clock \
  --native-platform --native-metadata --native-time --native-pre-init \
  --native-internal --native-console --native-sleep --native-sys-alloc \
  --native-alcu-init --native-utils --native-alloc-fatal --native-early-state \
  --native-unicode --native-afit-start --native-poll-wake --native-block-alloc \
  --native-alloc-prereqs --native-terminal-exit --native-global-alloc --native-errno \
  --native-safe-hash --clock-sample-age-ms 5000 \
  --otp-source /path/to/otp-29.1.2 --picolibc-source /path/to/picolibc \
  --output /fresh/erts-safe-hash
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-safe-hash --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign_256.rs \
  --disk-size-mib 32 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-safe-hash-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-safe-hash-run/disk.img --output /fresh/disk-inspection.json
```

The runner builds bundled AArch64 services with
`scripts/build-knytos-services.sh`. For host tests, run outside the repository:
`cargo test --manifest-path /path/to/knytos/Cargo.toml -p knytos-cabi -p knytos-rt --lib`.

| Artifact | SHA-256 |
| --- | --- |
| Bootstrap archive | `ffbd7e9634481b08d7db777af3b22d80dc12bb860bc088d43fa85e0292da0879` |
| Common allocator archive | `b218cef7c731e33b925898bd10bb38dabe434d0703a14eb582e43003e4d29891` |
| Unwrapped consumer ELF | `1885442ebea1e086743773d814f09794f54554f88f2d20f357af0cad95bc8239` |
| Kernel ELF | `26966ce9f1fe314f93f3871b69f9ae8eafbfb1cb9a0ea96298d2ef71179257d3` |
| Boot image | `306ad8d64e1e55d9658bcef936f940168893c9825965c6d909acffc8203c1afc` |
| c-erts-safe-hash-concurrent.elf | `53bb5abd076e5bfb448bfa0aaa8cc2a7098d5870b84b7a021253e58677d420f0` |
| c-erts-safe-hash-repeat.elf | `b2299c8c277dd848d5450947a3c4b3f6239a6706c5d567203d3b08b5e5f224d7` |
| c-erts-safe-hash-worker.elf | `616f6dd3e006d92a06fa77db6b1f562e5350745c27062b350b675389ed3886bc` |
| c-erts-safe-hash-size.elf | `779e6783631d18e8b5aab39f6f054bc359c9fb9682bcc94e0e2c5d7c80dde888` |
| c-erts-safe-hash-mutex-failed.elf | `6859e82ec309268393f5afd560d174d2a9787940da87c7450d8c100bd5d0d5a8` |
| c-erts-safe-hash-growth-limit.elf | `30c02e20c2ea5920dac41cb608d0173ca315b81d815ecc12ca99d2c58d600efd` |

The manifest records all six fixture identities, kernel/boot identities,
native source provenance, current input hashes and hashes of retained evidence.
Original absolute paths in raw commands identify the build location; supporting
results and diagnostics are version controlled here.

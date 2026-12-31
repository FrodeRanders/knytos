# Restricted worker callback contract

[`adapter.c`](adapter.c) implements the pinned engine's callback surface in
freestanding C. The same source has sanitized host execution and AArch64/x86-64
relocatable-link qualification. It is not linked into Knytos, and no native
launcher yet establishes its input lifetime, single-thread or clock contracts.
It has no Knytos syscall, host allocator, hardware mapping or service dependency.
The engine and adapter remain candidates for the selected
[isolated bootstrap domain](../../docs/architecture/acpi-bootstrap.md).

## Private image and lifetime

One private image supports exactly one `begin` attempt. There is no reset/reuse
API. The adapter copies the span descriptors and limits before engine execution;
it borrows their bytes. The parent must retain immutable input backing through
actual worker retirement. Caller pointers and the clock callback are a trusted
C interface inside that worker, not a wire format or authority supplied by AML.
No Rust layout bridge or input/result capsule parser is implemented here.

The image contains a fixed 4 MiB aligned heap, 4096 allocation records, 259 input
descriptors and 1024 view records. The recorded target objects contain 4,323,568
writable static bytes, not just the heap. Native launch must admit the complete
final image, borrowed input, metadata and stacks through existing owners before
publication. The arena neither adopts a capability nor releases physical memory.
Its internal accounting cannot refund kernel image or memory charges.

Allocation uses bounded first-fit search through sorted live extents. Metadata
has fixed image storage; payload extents are rounded to `max_align_t`, including
a nonzero extent for a zero-byte request. Free validates the exact pointer and
allocation kind before touching payload, clears the extent and removes its record.
Fragmentation can reject even when summed live bytes fit. The hard ceilings are
4096 live and 100,000 cumulative allocations; callers may lower ceilings, not
raise them. There is no allocation fallback, external heap or growth path.

The first observed failure is sticky. Further allocations and input maps reject;
free/unmap retain existing records and private bytes. No subsequent successful
engine status, callback or begin attempt clears the fault. The worker must stop
publishing, retain its accepted parent transaction and terminate through the
normal exact-domain retirement path. This deliberate retention needs no device
reset: the adapter can accept no external hardware work.

## Input phase and execution budget

Begin validates bounded, nonempty, nonoverflowing spans, rejecting physical or
virtual overlap, overlap with adapter storage and missing complete RSDP backing.
Addresses are synthetic capsule addresses, not physical map permissions. Views
may cover only one complete registered span range. Exact `(pointer, length)`
views have bounded reference counts; unmap must match an outstanding view.
No page-table operation occurs. Input bytes must already be immutable to the
worker. The host harness enforces read-only pages; native enforcement is pending.

Initialize and pin the DSDT and ordered SSDTs before `seal_inputs`. Sealing closes
all new mapping and RSDP lookup, including accesses that alias registered table
addresses. Existing views remain borrowed until valid unmap or worker retirement.
The callback boundary does not validate ACPI contents, installation policy or
table order; the future capsule frontend and engine policy must do so completely.

One deadline is captured at begin and cannot be restarted. The clock callback
must be nonblocking and nonreentrant, return monotonic nanoseconds and need no
key, service or hardware grant. Equality between samples is permitted; rollback,
read failure, reentry and deadline overflow reject. The worker budget is at most
250 ms and 100,000 dispatch checkpoints, shared by load and evaluation. The
future frontend must clip this local budget to the original parent deadline;
neither startup, unrelated wakes nor timeout permits replay or early release.
The C loops have fixed extent/count bounds, but checkpoints do not preempt an
individual C operation or establish native timing or peak-stack qualification.

## Serialization and denial

This profile has one engine thread and no registered interrupt or asynchronous
callback. Semaphores are private counters; an unavailable unit rejects for every
timeout value. No poll, sleep, scheduler wait or simulated readiness occurs.
Spinlocks use distinct typed records and reject recursion, held destruction,
incorrect unlock or logical IRQ-state nesting. IRQ tokens describe only private
serialization depth; these callbacks execute no privileged instruction and never
read, disable, restore or enable CPU interrupts. Sharing this implementation with
another thread, IRQ handler, kernel or broader engine profile is unsupported.

All port, PCI and MMIO widths deny without dereferencing their input/output
pointers or invoking a handler. IRQ installation, async work, firmware requests,
sleep/stall and the patched dynamic-table/Notify opcodes reject. Work completion
may return success solely because no work could have been accepted; a prior
fault still rejects. Logging discards messages without dereferencing them.

After copying a complete result and releasing all engine borrows, a successful
caller resets the engine. `finish` then requires sealed input, remaining time,
no fault, zero live allocations/views and balanced logical IRQ state. It ends
the private attempt; it is not a result validator, loan cancellation, CPU
quiescence proof or kernel retirement receipt. Failure forbids reset/replay as a
recovery mechanism and retains private state until actual domain disposal.

## Qualification and remaining integration

```sh
python3 -B scripts/test-aml-adapter.py \
  --llvm-bin /path/to/llvm/bin --output target/aml-adapter
```

The runner builds the exact pinned patched engine, checks target/header/import,
section and static-stack facts, then links the adapter against it for both
architectures. All 52 required callback/hook imports resolve strongly; the
recorded combined objects have no remaining external symbols. The four private
adapter entry points and engine exports must remain functions in executable
read-only sections. This is not a final signed ELF/load-segment check.
It requires Clang with ASan/UBSan host support, the LLVM object tools, the pinned
Rust linker and `iasl`; no tool or engine source is fetched.

ASan/UBSan host workers cover 47 direct cases and 18 real engine cases. Actual
engine success uses a monotonic host clock, read-only synthetic input and the
pinned depth/loop policy; rejected workers retain their RAM until process exit.
Five independently built mutations must fail their policy assertions, without
sanitizer faults. The [checkpoint](../../docs/reports/audits/2026-12-30-aml-adapter.md)
retains exact identities, diagnostics and the failed expectation preflight.
Sanitizers cover the enclosing static arena, not individual internal allocation
lifetimes or bounds; there is no per-extent sanitizer poisoning or red zone.

Native clock access, single-thread launch, admitted image/input/stack ownership,
bounded capsule/result framing, namespace-copy integration, cancellation/fault
retirement and pre-key phase separation remain unimplemented. Host process exit
and this adapter's zero counters grant no Knytos physical-release authority.

# Owning native timer-source pollset

2026-11-29, based on `71fa88a0` plus the identities in the
[manifest](../../plans/evidence/erts-pollset/summary.json).

The unfiltered native SMP campaign passes **135 signed fixtures and three
negative controls**, including both new pollset cases. Nine provider-omission
controls and strict fixture/common compilation pass. The successful focused
repeat and the failed development captures remain separate from this full run.

This step adds actual native operation custody and producer-driven waiting,
with kernel timers as the first source. It does not supply common `erts_poll_*`,
descriptor/socket readiness, driver dispatch or `erts_init_check_io`. The native
early prefix still ends after errno initialization. The existing common hash
and poll-thread interrupt owner remain separate integration prerequisites.

## Source and reactor ownership

`TimerSet` has eight fixed slots of real `Completion` owners. It reserves a
vacant slot and a nonzero domain-local identity before timer submission, then
publishes the accepted operation without another fallible allocation. Failed
submission retains prior work and burns only its unused token. Tokens never
repeat across cancellation, slot/set reuse or failed submissions. Saturation
and identity exhaustion reject before acceptance. These scalar observation IDs
are not capability handles, CQ cookies, cross-domain authority or reusable FDs.

The C ABI pollset retains its typed timer set, interrupt flag and sole CQ-zero
reactor lease together. Startup alone mutates source custody. Registered peers
may set the interrupt flag and wake that CQ, retaining their object borrow
through exact joins before destruction. Reset is startup-only. An independent
ring reader or another accepted operation needing ring records must be excluded
by the caller for the whole pollset lifetime. C event waits enforce their shared
lease; the raw syscall layer and independent runtimes do not automatically join
that lease protocol.

Each timer's real kernel producer posts readiness to CQ zero. Wait drains a
bounded ring prefix and observes actual terminal state through the retained
owner, never interpreting a CQ entry as completion. Stale/cancelled hints cannot
identify a successor token. A ready source is consumed once, while pending and
nonterminal observation rejection retain the exact source. The source's kernel
record and timer retain their existing captured generation/sponsorship.

One native monotonic deadline covers unrelated wakes; its remaining budget
does not restart. A final owner observation after the expiry sample handles a
racing completion. Readiness, timeout, manual interruption, lifecycle and waiter
admission rejection remain distinct. Non-success leaves the caller's output
unchanged. An observed operation error consumes only its own source and returns
a token-bearing unavailable result record.

Cancellation validates the exact token, removes its actual local timer and uses
the existing `Completion` cancellation/wait/close suffix. No C buffer or remote
loan is represented. Exclusive destruction cancels remaining timers outside
guards, drops the CQ lease and frees typed storage. C finalizers may close the
object. A still-live owner fences plain C heap disposal and aborts with the
complete typed owner retained. This is terminal retention, not a retirement
receipt or a generic remote-close/cancellation policy. The existing C18 family
records the containing owner; no new cleanup family or syscall ABI is added.

## Execution and logging

| Case | Contract exercised |
| --- | --- |
| 208 | Real kernel timer completion; zero and finite waits; a 30 ms budget under bounded unrelated-wake pressure; exact worker joins; cross-thread manual interruption; rejected worker mutation; eight-source saturation; stale tokens across cancellation and set reuse; pending-timer destruction; CQ lease release |
| 209 | Accepted timer remains with an unclosed typed pollset; C finalizer observes retained C backing; normal exit fences before plain heap disposal, then exact-domain abort is observed |

Case 208 reports `released_blocks=21 remaining_blocks=0 heap_peak=658099
sampled_stack=1008`. These are C allocation disposal and sampled usage
witnesses, not physical-domain retirement receipts or a maximum stack bound.

The wake-pressure fixture deliberately posts 150 unrelated hints with 2 ms
private timed waits. It is a bounded experiment, not production polling or a
fairness proof. Its 250 ms upper observation bound is selected before execution;
the actual wait budget is 30 ms. Production uses the real timer/CQ source and
one monotonic deadline. Interrupt set-before-wait persists, and observing a
ready timer takes precedence over a simultaneous interrupt.

Host tests exercise actual timer-owner success/failure/cancellation/drop paths,
stale identities across sets, one-shot terminal errors and nonwrapping token
exhaustion. Shared production wait policy tests cover decreasing remaining
budgets, early deadline wakes, expiry-racing completion and distinct rejected,
interrupted and expired results. These are host substitutions, not a guest
fault injection of kernel waiter/timer admission or heap/mapping exhaustion.

All **18 C ABI** and **77 runtime** host unit tests pass, along with four
serial-observation tests. Workspace formatting and Python compilation pass.

The C runtime now emits INFO `c.runtime` exit statistics and ERROR `c.runtime`
abort/unclosed-owner records, preserving existing message bodies and the kernel
LP/ASID/timestamp prefix. The pollset fixture emits `erts.io.pollset`. The full
runner checks structured exit records alongside existing terminal evidence.
The complete serial capture contains 42 structured runtime exits, 92 structured
runtime aborts and one unclosed-owner error.
No capture, log subscription, per-source storage or network log export is added.
The [logging plan](../../plans/userspace-logging.md) retains those stages.

## Capacity and development captures

The preceding 32 MiB campaign left 1746 free 512-byte blocks, or 893952 bytes.
The two new development ELFs alone use 763280 bytes before metadata and full
bundle changes. The full campaign explicitly selects 48 MiB before execution
to preserve headroom. Default 16 MiB disks, v4 extent rules and the reviewed
256-slot deployment profile are unchanged. Neither clock policy nor observation
deadlines are extended. This does not accept false extent exhaustion.

Read-only inspection verifies all **162 payloads**, disjoint allocations and
the exact reachable allocation bitmap on the 48 MiB disk, with **32458 free
blocks**. The complete cohort uses the corrected v4 extent selector without
a split run or increased descriptor limit.

The first qualification caught an unsafe omission-control setup: removing the
C ABI also removed `_start`, permitting section collection to discard the whole
consumer and accept the link with only a missing-entry warning. Independently
retaining `knytos_c_main` corrects that control. The original qualifier,
consumer, linker output, configure stdout and artifact identities remain in
the evidence directory. The original individual link command was not separately
retained; the recorded qualifier and inputs describe its construction. A
[controlled repeat](../../plans/evidence/erts-pollset/omission-control-commands.json)
using the original export reproduces unrooted acceptance and independently
rooted rejection.

The first guest attempt did not boot: QEMU rejected its local QMP Unix socket
with `Operation not permitted` inside the filesystem sandbox. Its runner,
result, QEMU diagnostic and ELF identities are retained separately; no serial
capture exists because the guest never started. The permission-enabled repeat
uses the same guest deadlines.

The first permitted guest probe caught a lease rejection bug at the second
pollset creation: eager `then_some(ReactorLease)` constructed and dropped a
lease on the rejecting path, clearing the original holder's flag. The exact
failure assertion and source are retained separately. Acquisition now uses
compare-exchange and constructs the lease only on success. The actual host
regression retains the first holder across repeated rejected acquisitions; an
[unsafe eager-construction control](../../plans/evidence/erts-pollset/lease-eager-control-run.txt)
fails that same test. The runner's original 60-second missing-success deadline
is preserved; it is not extended to conceal this failure.

Review also removed an unobserved fixture assumption that releasing the CQ
lease means no old work generation remains. The probe now permits a ready hint
or deadline after close, while requiring the lease to be available. That
change is separate from the observed lease-acquisition failure. Subsequent
qualification uses fresh final source. The focused repeat passes 13
images (11 base plus the two new probes) and three controls, then the full
unfiltered run passes all 135 images without extending any deadline.

## Reproduction and artifacts

Use the full flag chain in the
[registry report](2026-11-29-erts-safe-hash.md#reproduction-and-artifacts), adding
`--native-pollset`. It requires `--native-safe-hash` before creating output.
Use clean pinned sources and a fresh output directory:

```sh
python3 ports/libc/run-tests.py --erts-time-init \
  --erts-platform-build /fresh/erts-pollset --smp 2 \
  --resource-policy crates/catten/src/resource_policy/deployment_campaign_256.rs \
  --disk-size-mib 48 --otp-source /path/to/otp-29.1.2 \
  --picolibc-source /path/to/picolibc --output /fresh/erts-pollset-run
python3 docs/plans/evidence/erts-unicode/inspect-disk.py \
  /fresh/erts-pollset-run/disk.img --output /fresh/disk-inspection.json
```

The runner invokes the bundled AArch64 service builder and assembly-section
checks. Host tests run outside the repository with its absolute manifest path.
The [configure result](../../plans/evidence/erts-pollset/configure-result.json),
[commands](../../plans/evidence/erts-pollset/commands.json) and
[qualification](../../plans/evidence/erts-pollset/pollset-result.json) retain
strict compilation, all six unwrapped pollset references and nine omission
controls. Only the pre-existing optional weak entropy probe is permitted.
Common nonnative source/header preservation and signed-format checks remain
part of the complete native export. No dummy platform provider or foreign
polling backend closes the common check-I/O boundary.

| Artifact | SHA-256 |
| --- | --- |
| Bootstrap archive | `ffbd7e9634481b08d7db777af3b22d80dc12bb860bc088d43fa85e0292da0879` |
| SDK C ABI archive | `7213527c71c9f554d9b5cb74280107f8862cdcf2f2af9d4f4baabe24f91223e8` |
| Unwrapped consumer ELF | `4c07fb5c84551cff7cf1d5feb6c2f53c3e5b7e56553eb3070594613b920a76ec` |
| Kernel ELF | `64da3cc006d13e19d870f7d7d714dc0f42a485ef798fbcd7fdf4992ecb3841c2` |
| Boot image | `f006e6da6f4c23c937e3256168e21a918f36d5c74ece50277f45dfc5bf8f3496` |
| c-erts-pollset-timers.elf | `066990d3c32b444fe0b6d23d0651770f707cb94f7ec44a148fd6d65b9bce0083` |
| c-erts-pollset-unclosed.elf | `f46f47e59eac60e939f85184b2fb554e84b0f1914eaf2424e4395e9c240a60f2` |

Next source-specific operations must retain their memory borrows, exact roots
and charges behind the poll interest before common descriptor registration is
exposed. Removing an interest cannot cancel an uncertain loan or authorize
replay. Managed progress, poll-thread association, full check-I/O/startup,
continuous clock refresh and coordinated halt remain open.

The manifest records post-signing ELF hashes. Retained fixture build manifests
describe their separate pre-signing build identities and source inputs; those
unsigned hashes are not substituted for the executed signed artifacts.

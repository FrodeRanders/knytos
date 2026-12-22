# Cooperative retirement of the idle OTP fixture

On 2026-12-22 two signed replacements of the driverless `stop_service`
fixture completed with **six exact worker joins, acknowledged retirement and
no force**. Both used the same two-second grace as the [forced application
stop control](2026-12-22-erts-otp-stop.md). The default packaged service still
uses its separate zero-grace control.

## What the captures establish

Both runs observed one reason-1 dispatch to the original init PID, the
matching observer's stop request, application preparation, child shutdown,
application stop and init cleanup. Five producers reached idle before the
dispatcher drained. The worker join record followed successful ethread roster
shutdown. Startup then cleared its thread events, closed the pollset and
flushed output. C termination released 1712 tracked blocks with zero remaining.
The supervisor acknowledged ASID 18, generation 1 and recorded
`principal=0xa4497f1c63450bbf acknowledged=true forced=false` before the C
successor reused ASID 18. The successor exited with zero remaining blocks.

| Capture | Original kernel deadline (ms) | Dispatch to six joins | Dispatch to retirement receipt |
| --- | ---: | ---: | ---: |
| Run 2 | 18876 | 48.436 ms | 68.006 ms |
| Run 3 | 19151 | 57.034 ms | 78.263 ms |

Durations use differences between serial timestamps. Their origin differs
from the kernel deadline epoch. These observations establish no latency bound.
The verifier requires ordered stage records from the predecessor's lifetime,
an empty tracked heap, exact acknowledgement and a matching retirement
receipt before successor launch. It rejects 17 corruptions per passing capture.
Exit observation permits release of worker borrows. It does not certify kernel
stack reaping or physical reclamation.

The [lifecycle contract](../../reference/erts-lifecycle.md#cooperative-retirement-of-the-idle-fixture)
describes the terminal barrier and its limitations. The dispatcher has a
stack-local callback, so workers retain their stacks and thread-local events
until every participant has stopped VM work. No general VM restart, busy
shutdown, arbitrary native operations, node shutdown or partial boot is
qualified. The outer supervisor still enforces the deadline during blocking
joins. The runtime samples the current deadline after finalizers and heap
cleanup. That check cannot make publication and acknowledgement atomic.

## Build and verification history

The first build failed compilation because a helper was annotated nonreturning
while OTP's visible thread-exit declaration permits return. Removing the
unsupported annotation allowed build 2 to link. No guest ran from build 1.
Run 2 passed. Its first offline missing-stage mutation raised a substring
lookup exception. The corrected verifier checks stage presence first and
rejects the mutation through its assertion path. Build 3 also compares the
captured application files with the checked-in resource and a deterministic
recompilation. A same-name resource with one extra whitespace line was
rejected. The two successful builds produced byte-identical unsigned images.

The [evidence ledger](evidence/2026-12-22-erts-native-join/SHA256SUMS)
includes both build manifests, the initial compiler error, raw serial logs,
runner results and checker sources. Build 2 script copies were reconstructed
and checked against the manifest hashes. The unsigned image SHA-256 was
`41082751e413d82bf94a4be5edbdb2186ab0c75c243b479840e5d031b007b384`.
The signed predecessor SHA-256 was
`971de1b2560a3aae593ca8d81d11da3a63005ac393986325e8dc78ff9630557e`.
Executables, external source trees and signing material are excluded.

## Reproduction

Use the [application stop build recipe](2026-12-22-erts-otp-stop.md#reproduction-and-evidence)
with a fresh output directory and replace `--stop-probe` with `--join-probe`.
Keep two normal schedulers and the same OTP compiler, fixture and deployment
settings. The runner selects the expected disposition from the build
manifest. To replay the archived observations from the repository root, run

```sh
evidence=docs/reports/milestones/evidence/2026-12-22-erts-native-join
(cd "$evidence" && shasum -a 256 -c SHA256SUMS)
python3 ports/erts/tests/check-stop-probe.py "$evidence/run2"
python3 ports/erts/tests/check-stop-probe.py "$evidence/run3"
```

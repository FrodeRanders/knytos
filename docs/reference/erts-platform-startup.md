# Native ERTS platform startup

`--native-sys-init` selects the AArch64 interpreter platform initializer after
`--native-sys-env`. The native `erl_sys_init` accepts startup once, after
validated system arguments and the synchronized environment. Its phases are:

| Phase | Retained state |
| --- | --- |
| 0 | Earlier allocator, I/O, progress, late-thread and environment graph |
| 1 | Stream preparation entered |
| 2 | Actual fixed-stream configuration completed; float preparation may have entered |
| 3 | Stream setup and floating-point readback completed; readiness published |

Readiness uses release/acquire publication. Repeated, worker and missing-
prerequisite calls reject before changing FP state. Stream or float preparation
failure retains the complete earlier graph and its original allocations through
terminal abort. No partial destruction, initialization replay or finalizers are
authorized. Float phases separately distinguish unstarted, entered and verified
preparation. A failed hardware readback retains entered preparation.

The real Picolibc `setvbuf` locks the existing fixed stdout stream. That stream
already delegates line buffering to the Rust console, so this configuration
creates no C heap buffer. Input, terminal modes, Unix descriptors and signal
dispositions remain outside this headless profile.

The native float hook writes zero FPCR/FPSR and verifies both registers. This
establishes round-to-nearest, gradual underflow, ordinary NaNs, masked exceptions
and clear status on startup. The existing kernel owns each thread's FP/SIMD
context and fresh-worker controls; native ERTS does not reconstruct that owner.
Workers retain their individual control/status values across event waits and
syscalls, and exact joins end their payload/event borrows.

The interpreter uses upstream value-based error checks: nonfinite results take
the error action; finite inexact or subnormal values do not become errors merely
because sticky status is set. The exception-context macro argument is unused,
matching the upstream policy; it supplies no signal or per-process exception
tracking. The [math-BIF contract](erts-math-bifs.md) qualifies bounded term
operations using this policy, including finite ERANGE acceptance and late EDOM
fragment retention. Managed arithmetic and interpreter integration remain open.

The pinned `sys_float.c` conversion algorithms operate on caller-owned buffers.
Parsing requires a valid writable NUL-terminated string and a writable result;
its comma fallback may change the separator. Numeric rejection does not promise
an unchanged result. Formatting requires writable storage matching its supplied
capacity. Native scientific formatting rejects precision above `INT_MAX` or
at least the output capacity before writing, then passes the checked `int`
precision to the actual formatter. Qualification covers bounded vectors, subnormals, overflow/underflow,
syntax errors and output truncation; it does not establish complete Erlang BIF
compatibility.

These hooks qualify platform completion in the selected component graph.
The [fixed native `early_init`](erts-early-startup.md) integrates these hooks.
Managed participant publication, initialized time supervision, drivers, full VM/BEAM boot and coordinated halt remain open. The
[M5 step](../plans/erlang-m5-sys-init.md) records acceptance, and the existing C18
row retains the containing-owner scope.

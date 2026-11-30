# Integrated native ERTS early startup

`--native-early-init` requires `--native-sys-init` and selects one guarded native
`early_init` in the pinned `erl_init.c`. Both `erl_start` and the qualification
entry `erts_knytos_early_init` call that same function. This integrates the
reviewed native constructors; it does not execute the entire nonnative startup
body, start managed participants or boot the official VM.

The caller provides writable `argc` and pointer slots for the exact profile from
`erts_knytos_early_profile`, including its trailing NULL. Pointer slots stay
borrowed until return. Strings must be readable and NUL terminated within 128
bytes. The complete vector is validated before any mutation; startup identity
and fresh graph guards precede argument access. Once admitted, slots are
canonicalized to immutable static strings. Runtime globals therefore cannot
retain the caller's mutable string storage. The actual common saved-argument
routine separately owns its copies.

The reviewed profile selects one normal scheduler, one dirty CPU scheduler,
one dirty I/O scheduler, no async workers, local allocator strategies and one
poll thread/pollset without a scheduler pollset. This is a fixed constructor
profile, not a general command-line interface. The 29-token vector goes through
the real allocator parser (11 tokens remain), then the real I/O parser (five
remain). Each parser compacts the same pointer slots; the native coordinator
clears the complete trailing range before the next strict boundary. Scheduler
options remain available to subsequent VM startup.

| Phase | Complete retained prefix |
| --- | --- |
| 0 | Unstarted; entry preflight has not committed |
| 1 | Canonical argument slots published; allocator prefix may have entered |
| 2 | Allocator/errno prefix complete; actual I/O constructor may have entered |
| 3 | I/O graph complete; progress/queue/utils constructors may have entered |
| 4 | Progress/queue/utils complete; late-thread helper may have entered |
| 5 | Late-thread helper complete; actual system-argument/environment import may have entered |
| 6 | System arguments complete; actual platform initializer may have entered |
| 7 | Platform completion and upstream tail defaults complete; ready |

Phase publication uses release/acquire ordering. Readiness may be read by native
workers after their ordinary publication; detailed snapshots are startup-only.
A phase describes entry into the next operation, not its completion. Each
component retains its own finer-grained preparation fence and owning backing.
Repeat, worker, invalid-profile and out-of-order calls reject through bounded
fatal diagnostics and domain abort. A failure retains the entire accepted graph,
argument storage, pending sources and original backing. No partial destruction,
constructor replay or finalizers are authorized by rejection.

The actual CPU discovery result remains unavailable (`-ENOTSUP`) and is returned
unchanged. The selected scheduler count is one; returning a fabricated discovered
count would erase that distinction. The common progress core reserves four
managed and two unmanaged slots. Reservation, an unmanaged delay/continue pair
and an unchanged initial progress value do not register a managed participant
or establish a grace period.

The tail writes the actual ETS move/compression flags and distribution busy
limit from byte-identical pinned `erl_db.c` and `dist.c` objects. These defaults
are not ETS table initialization or distribution startup. Whole modules compile;
section garbage collection retains the required data in the bounded consumer.

The [acceptance step](../plans/erlang-m5-early-init.md) covers one timer through
the real native poll interface, signed environment reads by a real worker,
exact joins, and injected unstarted constructor-boundary rejection after accepted
prefixes. Those injections are not heap/mapping-exhaustion tests. The runtime
pollset owner retains its source; numeric observation tokens are not capability
owners. Readiness and snapshots supply no physical-retirement authority.

The [common time core](erts-time-core.md) now initializes the actual supervisor
and finite startup poll deadlines after this entry returns. Managed cohort
publication, active queues, periodic correction/refresh, scheduler timer wheels,
managed driver dispatch, remaining emulator initialization,
authenticated preloaded modules, first official BEAM execution and coordinated
runtime halt remain separate gates.

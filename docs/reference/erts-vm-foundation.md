# Native ERTS VM foundation

`--native-vm-foundation` shares the actual native `erl_init` prefix with
`erts_knytos_init_vm_foundation`: global literals, monitor/link layout, unique
counters/reference tables, process-signal constants and common time setup.
Startup must have completed native early initialization and must not already
have entered any foundation component or time construction. Readiness follows
all five real constructors. The reviewed time profile remains correction on,
multi-time-warp; other native `erl_init` time parameters reject.

| Foundation phase | Retained prefix / next entered work |
| --- | --- |
| 0 | Unstarted; preflight has not committed |
| 1 | Literal constructor may have entered |
| 2 | Literals complete; monitor/link layout may have entered |
| 3 | Layout complete; reference/unique setup may have entered |
| 4 | Unique counters complete; signal constants may have entered |
| 5 | Signal constants complete; actual common time may have entered |
| 6 | Time resolution checked; foundation ready |

Literal phases distinguish mutex entry, prepared mutex, initial chunk and
registered tagged empty tuple (1–4). Unique phases distinguish reference/table
entry, completed reference tables, monotonic counter and all unique counters
(1–4). Finer reference witnesses count the accepted owner, completed hashes and
prepared rwmutexes. All accepted chunks/tables/locks remain runtime-owned on
failure. No partial destruction, replay or finalizers are authorized.

Readiness uses release/acquire publication. Native workers may use the qualified
raw identifier functions after publication. Detailed snapshots are startup-only;
observe under actual worker gates or exact joins. Identifier arrays and counts
are not capabilities, managed progress or cleanup receipts.
Each native event admits one waiter; cohort barriers therefore use private
ready/go/done/finish events per worker, retained through the exact joins.

The native seed reads the already-published, age-checked UTC clock and preserves
the upstream seconds/microseconds arithmetic. No gettimeofday compatibility API
or fabricated entropy is supplied. Ordinary reference arrays from unregistered
native workers carry the global thread-zero component. These and the raw unique
counter values are domain-local inputs to later term construction, not a proof
of cross-node/restart reference identity or complete Erlang BIF semantics.

Startup owns literal allocation/register pairs. Allocation retains the literal
mutex until registration; a rejected growth must terminate while retaining the
complete graph and borrow. The initial region contains 65536 words; subsequent
chunks follow the unchanged common requested-size-plus-512 policy. Tagged terms
must refer to the current prepared range, and off-heap elements require their
own later ownership qualification. Only the empty tuple is populated by this
constructor; OS/version, distribution flags and file-suffix literals remain later
startup responsibilities. The bounded tests use plain integer tuples.
Workers read published constants and generate identifiers; they do not mutate
global literals.

In this opt build, the actual monitor/link constructors validate layout and the
process-signal constructor checks constants. Successful execution does not
publish monitor objects, deliver process signals or supply Unix signal handlers.
The later [process-index step](erts-process-core.md) constructs the empty process
table and its prerequisites. Live processes/table mutation, atom tables,
scheduler thread entry, monitor and message operations, correction producers, authenticated
modules and VM/BEAM boot remain open. The
[lifecycle bridge](erts-lifecycle.md) likewise remains unimplemented.

The [scheduler-layout step](erts-scheduler-layout.md) constructs the actual idle
scheduler records and dependencies; active scheduling remains unqualified.

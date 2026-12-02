# Native empty catch and code-range storage

`--native-code-storage` follows [term providers](erts-term-core.md). The archive
contains complete actual `beam_load.c`, `beam_catches.c` and `beam_ranges.c`.
Their `init_load` constructor is the same function called later by native
`erl_init`; the controlled fixture enters it after BIF metadata to qualify its
independent storage prerequisites. Interpreter initialization and file/code
loading do not occur.

| Phase | Accepted work |
| --- | --- |
| 0 | No constructor entered |
| 1 | Startup owner/prerequisites checked; actual catch pools being constructed |
| 2 | Catch pools complete; actual range sets/literal scratch being constructed |
| 3 | Storage ready, published with release/acquire ordering |

Like other integrated early-startup fixtures, these deployments require the
existing signed `time=call` grant. Compiled providers and constructor readiness
supply no launch authority.

Startup identity and attempt checks precede mutation. The catch constructor
allocates one 1024-slot vector shared by three pools. The elements remain
uninitialized because no catch has been published; valid capacity is not valid
content. Native active/staging catch reads check readiness and the pool's high
mark before reading an element. Empty-slot reads terminate with no new backing
or cleanup. Staging, insertion and deletion remain gated at entry.

The range constructor initializes three empty sets and allocates the real
crash-dump literal scratch vector with eight pointer slots. The scratch entries
are not observed or treated as live literals. `erts_ranges_sz()` counts range
entry capacity only, so zero does not establish an allocation-free constructor.
Native empty lookup returns before doing arithmetic on a null array. Actual
function-info and address lookup return absent from startup and a worker; the
pure current-MFA setter borrows caller-owned metadata synchronously. The fixture
probe is ordinary data, never executed or registered as code.

Snapshots are startup-only scalar observations of completed prefixes. They do
not inspect uninitialized slots or manufacture ownership from counters. During
literal scratch rejection, all three catch pools retain their shared vector and
all three range sets remain initialized. Constructor repetition, wrong-thread
entry, missing BIF readiness and direct child entry reject before mutation.
Worker rejection retains its busy TSE and containing join owner until domain
abort. The pending timer, table backing and original allocation graph remain
owned through every terminal failure, without finalizers, rollback or replay.

Read-only worker borrows end at exact native join. Only then does ordinary
single-threaded C termination dispose retained plain backing through the existing
runtime list. This does not qualify generic loader destruction, literal/code
retirement, purge, code barriers or concurrent table mutation. Logs, absent
lookups, zero counters and C exit do not grant root-retirement authority; the
receipt-owned deployment agent remains responsible for actual reclamation.

All catch staging/population/deletion and range staging/update/removal functions
reject on native entry while their complete operation owners are unqualified.
The original bodies and nonnative preprocessing remain intact. Whole-module
compilation does not qualify file parsing, authentication, code publication or
BEAM execution. The interpreter still requires the broader opcode-handler and
BIF dispatch closure.

INFO `erts.code.storage` records success through common console framing.
Independent capture/subscriptions and file/network sinks, interpreter/BEAM
execution, managed scheduling and orderly OTP shutdown remain open.

The [value-copy continuation](erts-value-copy.md) adds actual process-independent
sizing/copying and interpreter map/fun helpers on caller-owned heaps.

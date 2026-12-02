# Native empty VM tables and message-reference pool

`--native-table-core` follows [atom initialization](erts-atom-core.md).
The native `erl_init` sequence and qualification entry share the actual export,
record, module, registration and message constructors. Initialization remains
single-threaded, without a managed progress cohort or scheduler identity.

| Phase | Entered constructor |
| --- | --- |
| 0 | Preflight: startup owner, fresh attempt, atoms ready, no progress participants |
| 1 | Export staging lock and three empty hash/index tables |
| 2 | Record staging lock and three empty hash/index tables |
| 3 | Three empty module hash/index tables, three old-code rwlocks and byte counter |
| 4 | Registration rwlock and empty hash |
| 5 | Scheduler-preferred message-reference pool |
| 6 | Ready, published with release/acquire ordering |

Each constructor rejects a repeat, non-startup caller or incorrect enclosing
phase before mutation. The actual index object owns its independent prefix
observers, avoiding a dependency on later constructor providers in earlier
qualification archives. Actual constructor entry explicitly selects the family;
allocator type cannot identify it because fun and export tables share a type.
Observers distinguish entry into each index, completed
hash initialization and completed directory allocation. Export/record entry into
the first index follows actual staging-lock and atomic setup. Module old-code
locks are counted only after their successful initialization.

Snapshots are startup-only and take no locks. They inspect only completed
hash/directory prefixes, original callbacks, empty entry/segment state, limits,
byte counters, registration state and initialized message-pool chunks. A hash
can be complete while its directory allocation has rejected. The complete
accepted constructor graph and original backing remain retained through terminal
rejection; empty tables and successful snapshots authorize neither destruction
nor physical replay. No partial cleanup or finalizer path is introduced.

Native workers use actual export and record lookup under their staging rwlocks,
and module lookup while borrowing initialized old-code locks. All three code
indices remain empty. Actual message-reference allocation on an unmanaged native
worker uses the common allocator fallback because scheduler TSD is null. One
experiment owns that unpublished reference through the exact worker join, then
releases it through `erts_free_message_ref`. The initialized scheduler pool stays
idle. This does not qualify scheduler pool consumption, message delivery or
general message/factory cleanup.

Success emits INFO `erts.startup.tables`. General export/record/module mutation, live
process or port registration, managed scheduling, BIF execution and later driver initialization,
interpreter initialization and execution, authenticated preloaded modules and
orderly OTP shutdown remain open. No UNIX signal emulation is added.

The [BIF metadata continuation](erts-bif-core.md) creates the first nine startup
exports and shared fun literals, process-info keys and native OS identity.

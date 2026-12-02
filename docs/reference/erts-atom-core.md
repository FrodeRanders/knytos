# Native atom initialization and fixed heap factories

`--native-atom-core` follows the [code-table foundation](erts-code-foundation.md).
Native `erl_init` already calls the actual `init_atom_table`; qualification calls
that same constructor. The current native argument profile selects the common
1M-entry atom limit. No preloaded Erlang module or interpreter loop starts.

| Phase | Accepted prefix / entered work |
| --- | --- |
| 0 | Preflight: startup owner, fresh attempt and code foundation ready |
| 1 | Atom rwlock creation |
| 2 | Common atom hash and index-directory construction |
| 3 | Actual predefined atom records, literal names, hash insertion and index segments |
| 4 | Ready, published with release/acquire ordering |

The generated table supplies 1150 predefined names in their actual ordinal order,
containing 11941 text bytes. Their records, UTF-8 bitstrings and literal tags are
constructed by the common atom, literal, binary, hash and index implementations.
The predefined maximum name length is 41 bytes, within the common inline-binary
limit. Snapshots distinguish accepted record allocation, completed literal
registration, hash publication, index publication and segment ownership.

Hash insertion precedes index-segment allocation. A first-segment failure can
therefore retain one hash-owned atom/literal with zero indexed entries; a second-
segment failure can retain 1025 hash objects with only 1024 indexed entries.
Literal-growth rejection can instead retain a private atom record, the original
literal reservation/filler and a held literal lock, before hash publication.
Snapshots take no locks and read only initialized prefixes under caller-owned
startup gates. None of those partial states grants cleanup or replay authority.

After readiness, startup can insert atoms through the actual ASCII/UTF-8 paths.
Duplicate insertion returns the existing index. Malformed UTF-8 and overlength
untruncated names reject without mutation. Startup-only creation preserves the
existing native literal allocator boundary; worker/managed creation remains
unqualified and rejects before atom/literal mutation. Native workers can look up
predefined and startup-created names under the actual atom rwlock. Their name
and table borrows end at exact join.

## Fixed factory boundary

The complete common message and bitstring modules supply the static factory and
binary constructors. Native heap production currently accepts `FACTORY_STATIC`
only. Mode, pointer span and capacity checks precede cursor mutation. The actual
fixed-factory cursor path is retained; growth rejects locally instead of entering
process/message heap growth and its uninitialized cleanup dependencies.

The common binary constructor also validates mode, capacity and rounded size
before allocating a reference-counted binary. It retains the actual inline and
reference-counted representations. Tests cover zero bytes, the 64-byte inline
boundary and the 65-byte reference-counted boundary. One experiment owns the
static heap, off-heap chain and sole normal-binary reference through worker joins;
explicit `erts_bin_release` consumes that reference afterwards. No generic
factory close/undo, node cleanup or fabricated allocation provider is supplied.

The native binary module excludes unused software FP16 conversion helpers only
when its existing native `_Float16` path is selected. Nonnative preprocessing
preserves the pinned source/header behavior. The complete generated name module
and actual provider omissions are part of export qualification. The earlier
code-foundation archive retains the real atom phase observer needed by common
index instrumentation; it does not initialize atoms during that earlier stage.

Success emits INFO `erts.startup.atoms`. General factory growth/cleanup, managed
atom creation, interpreter/BEAM execution, managed scheduling and orderly OTP
shutdown remain open. [Empty VM tables and the message-reference pool](erts-table-core.md)
follow this constructor. Valid static-factory behavior is qualified; this boundary is not a general
process/message factory implementation.

The [term core continuation](erts-term-core.md) adds actual term hashing and
static map construction while retaining the same general factory-cleanup gap.

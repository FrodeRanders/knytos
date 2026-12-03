# Native BIF metadata and disabled dynamic loading

`--native-bif-core` follows [empty VM table construction](erts-table-core.md).
Native `erl_init` and qualification share the actual `erts_bif_info_init` and
`erts_ddll_init` calls. This initializes metadata; no BIF or export trampoline
executes as Erlang code.

| Phase | Entered work |
| --- | --- |
| 0 | Preflight: fresh startup owner, table core ready, no progress participants |
| 1 | Actual BIF trap exports, process-info keys and native OS identity |
| 2 | Actual common dynamic-loader initialization with the no-DDLL backend |
| 3 | Ready, published with release/acquire ordering |

The info constructor creates nine real export blobs and shared fun literals in
code index zero. Their MFAs, external fun headers, literal tags, export pointers
and three trampoline bindings are checked. Trampoline opcodes remain zero and
the other two code indices remain empty. Export creation is fenced to this
startup interval; repeat, worker and out-of-order entry reject before publication.
The [code-lifecycle continuation](erts-code-lifecycle.md) later admits exactly two
prescribed metadata MFAs, once and in order, through the same export owner before
closing it again. General export creation/staging and code execution remain
unqualified.

Snapshots distinguish accepted private blob allocations, completed shared-literal
reservations/registrations, completed object initialization, hash publication and
indexed entries. Allocation counters are cumulative, not a census of objects
that remain private. Literal growth can reject with a private charged blob and
both staging and literal locks retained. Segment allocation can instead reject
with one initialized hash-owned export/lambda and no indexed entry. Snapshots
take no locks and read only initialized prefixes under startup gates.

The original process-info constructor builds its actual static 17-key list.
Workers borrow it and the nine trap records after readiness, use actual export
lookups, then join exactly. Those terms and records remain part of the containing
runtime graph. No process-info BIF execution, process heap or managed participant
is supplied.

The native identity provider supplies `{knytos,native}` through the actual atom
and global-literal constructors. These are informational platform labels, not
kernel attestation or admission classification. `os_flavor` validates capacity
before writing its borrowed buffer. The original common temporary allocation is
released on success and retained through terminal rejection while still owned.

Knytos exposes no runtime kernel-release observation to C. Native initialization
therefore marks the version unavailable; the compiled native
`system_info(os_version)` branch raises `notsup`. Neither the C ABI version nor a
build-time package version is reported as the running kernel release. That BIF
branch is compiled, not execution-qualified; a real kernel-release observation
and Erlang-level query qualification remain open.

The complete pinned loader adapter supplies its existing no-DDLL branches.
Native compilation forbids the `dlopen`/`dlfcn`/`dlvsym` configurations and omits
only unused dynamic-loader bookkeeping. Open, symbol/version lookup, driver/NIF
initializer lookup and close return `ERL_DE_ERROR_NO_DDLL_FUNCTIONALITY`, preserve
outputs and acquire no resource. This supplies no dynamic driver or NIF loading.
Nonnative preprocessing preserves the pinned source.

All accepted exports, literals, buffers, locks, pending sources and original
backing stay in the complete constructor operation through terminal rejection.
No partial cleanup, finalizer, physical replay or release authority follows from
logs, counters or timeouts. Kernel receipt-owned retirement remains separate.

Success emits INFO `erts.startup.bifs`. Interpreter initialization/execution,
general table mutation, authenticated preloaded modules, managed scheduling,
driver/NIF operation and orderly OTP shutdown remain open.

The [term core continuation](erts-term-core.md) qualifies actual value-term
hashes and static flatmap/HAMT constructors, with a shared IOV tail correction.

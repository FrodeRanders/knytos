# Application environment from launch configuration

Applications receive environment data through the existing read-only launch
manifest, available from `Context`. The C runtime turns that configuration into
`envp` and installs `environ` before C constructors. ERTS imports the original
validated configuration into its own synchronized common environment tree.
Environment entries carry application data, never capabilities or trusted
resource classification. Treat every value as visible to anyone allowed
to inspect the replicated deployment descriptor. Keep passwords and private
keys in [sealed connector profiles](../architecture/deployment-secrets-and-operations.md).
A read-only mapping protects integrity inside the application. It provides
no confidentiality for the descriptor.

## Publication and wire contract

`cluster-sign deployment-sign` accepts repeatable `--env=KEY=VALUE` options;
values may contain additional `=` characters and may be empty. Names are
case-sensitive. The complete environment is covered by the deployment signature
and release digest. Changing it requires a new deployment sequence under the
existing same-sequence conflict rule.

```text
cluster-sign deployment-sign app.cdep app releases/app.elf \
  app.elf 0 42 16 8 5000 private-key.hex \
  --env=GREETING=hello --env=EMPTY= time=call
```

The current `CDEPLOY6` 152-byte header uses bytes 42–43 as a little-endian u16
environment byte length. The exact environment bytes follow the last grant;
the signed total length includes them. Zero length means absent. A nonempty
payload must decode completely as the following versioned record. There is no
untagged alternative, truncated acceptance or malformed-to-empty fallback.

| Field | Encoding |
| --- | --- |
| Magic/version | Eight bytes `KENV0001` |
| Entry count | Little-endian u16 |
| Reserved | Two zero bytes |
| Each entry | u16 key length, u16 value length, key bytes, value bytes |

There are at most 128 entries, 256 bytes per key and 4096 bytes per value.
Keys are nonempty and contain neither NUL nor `=`; values contain no NUL.
Duplicate keys and trailing bytes reject. Values are bytes, with no implicit
Unicode normalization. The complete initial record is bounded by the existing
1024-byte manifest data area, including its header and entry lengths.

After descriptor verification, the kernel prepares the complete manifest count
and byte bounds before creating the domain. It copies this record into one
zero-flag `Bytes` entry named `env`; the original descriptor remains the signed
grant profile. The encrypted connector launch path publishes the same signed
environment beside its separately owned operational profile. Both paths retain
their existing domain transactions, source borrows and capability owners.
This uses the existing config page and `_start` contract.

## Application access and lifetime

Rust applications can use `ctx.manifest_bytes_value(environment::KEY)` and
`knytos_launch::environment::Environment::decode`. The strict byte accessor
rejects duplicate, invalid-kind, flagged or invalid-range matching records.
Absence returns `None`. The general manifest iterator's skip behavior is not
used for this field.

The C runtime validates the entire record before allocating or publishing
`envp`. Nonempty environments use one pointer-aligned CRT-owned C heap block
containing a null-terminated pointer vector and copied `KEY=VALUE` strings.
Empty environments need no allocation. `main` may accept
`int main(int argc, char **argv, char **envp)`; `argc` remains one and
`argv[0]` remains `knytos-c`. `getenv` reads the installed C environment.

`envp` and its strings are borrowed: callers must not free them. The CRT retains
the block through constructors, main, exact worker joins and finalizers, then
releases it with the ordinary C heap. Invalid input or unavailable startup
storage aborts before constructors. No kernel capability is adopted.

The checked C functions `knytos_environment_count` and
`knytos_environment_entry` expose borrowed key/value spans in the original
immutable launch page. Invalid index/output preserves the output structure.
These spans remain valid for the domain lifetime and are distinct from C's
writable copy. They must not be freed or changed.

## ERTS adaptation

`erts_sys_explicit_host_getenv` reads the immutable launch environment, including
before ERTS allocator bootstrap. Missing keys preserve caller outputs; an
undersized buffer reports the required NUL-inclusive size. ERTS global mutations
do not change this original configuration.

After qualified late startup, `erl_sys_args` validates its borrowed argument
vector and prepares the real native rwmutex, common tree and copied launch
entries. Readiness publishes only after complete import. Lock/import failure
retains the complete accepted prefix through domain abort, without finalizers
or initialization replay. The native argument vector is not modified.

Common native byte operations preserve the upstream tree algorithms. Each
instance permits at most 128 entries and 65536 key/value bytes, plus bounded
node overhead. Aggregate allocation remains subject to the existing C heap and
kernel backing limits. Replacement prepares a fallible complete node before
changing the old tree or counters. Rejection preserves original data. Native
merge failure is terminal and retains its accepted target prefix and complete
source; traversal is explicitly unordered. Identity merge is a no-op.

Local trees need exclusive caller ownership. The global tree is borrowed only
through its real read/write lock. Callers exclude writers and end all borrows
before clear; callbacks must not mutate the tree being traversed. Native
explicit-8bit get rejects invalid/undersized requests without changing output;
success copies and NUL-terminates. Native `erl_sys_init` and floating-point setup
are qualified in the separate [platform contract](erts-platform-startup.md).
The [environment-BIF contract](erts-env-bifs.md) qualifies bounded string-term
conversion, independent result lists, Unicode/byte fallback and synchronized
get/put/unset/enumeration on an unpublished Process. Native term checks preserve
the byte bounds before lookup/allocation. Port environments, managed execution,
full VM boot and coordinated halt remain separate gates.

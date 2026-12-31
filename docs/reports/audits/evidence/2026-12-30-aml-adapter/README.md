# Restricted AML callback evidence

`final/results.json` records the accepted two-target links, 65 host cases and
five mutation controls. `final/core/results.json` is the pinned baseline core
manifest. Per-target object facts, headers and original stack records identify
the closure checks; command logs and test outputs retain diagnostics. Mutated
adapter sources are preserved next to their failed policy assertions. The
compiled synthetic fixture is retained with its source identity in the manifest.
Binaries/archives are identified by SHA-256 rather than included.

`preflights/` is separate historical evidence: the first runner failed on an
incorrect numeric expectation for dispatch exhaustion. The failed assertion and
its command/manifest are retained. The next 61-case, 62-case/five-control and
65-case/five-control runs passed before the final link-audit refinement. Initial
host links warned that the test-only input alignment was reduced from 64 KiB to
16 KiB; the final harness requests 16 KiB and confirms read-only mapping.
Earlier source versions and host binaries were not separately retained; their
identities remain in these manifests. Do not treat passing repeats as removal
of the preserved failed run.

These files are immutable historical captures. Current contracts live in
`tools/aml-native/adapter.md`; private counter disposal and process exit do not
qualify Knytos root, input-borrow, stack or physical retirement.

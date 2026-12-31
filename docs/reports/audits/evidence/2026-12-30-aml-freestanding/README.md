# Freestanding AML qualification evidence

`final/results.json` is the accepted two-target/14-control manifest. Per-profile
manifests retain commands, source/header/object/archive hashes, imports and stack
records. `object.json` retains ELF section/symbol facts. `.su` files are original
compiler stack records. Command logs use `.txt` to avoid ignored log paths.
Control source/header files and mutation commands are retained; no engine code
was executed. Binary intermediates are identified by SHA-256, not included.

`preflights/` keeps earlier checkpoints separately. The qualification-1 and final
names were early passing eight- and ten-control runs. The qualified run failed
because its writable-code mutation targeted an absent optimized section name;
its base/mutated ELF facts and exact mutation command are retained. The final
run resolves the actual section containing `uacpi_eval`. Tool-location failure
scope and capture limitations are recorded separately.

These files are historical evidence. Update living contracts for future work;
do not rewrite this checkpoint or its checksum list.

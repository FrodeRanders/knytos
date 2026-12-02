# M5 native value copying and interpreter lookups

Select `--native-value-copy` after `--native-code-storage`. Build complete actual
`copy.c` and `beam_common.c` as the next interpreter providers. Qualify flat
sizing, nonsharing copies and immutable map/fun helpers on caller-owned heaps,
without supplying a placeholder Process or initializing the interpreter.

## Acceptance

- Strict-compile both complete modules and the fixture. Verify both sources
  byte-for-byte against the pin. Link an unwrapped retained consumer without
  strong imports; eight provider omissions must remove every archive copy and
  reject with the actual expected symbol.
- Size and copy all 41 existing value vectors into a checked static factory,
  then copy those results into a second worker factory. Verify destination
  cursor/size agreement, equality and portable hashes against the independent
  OTP oracle, plus within-runtime internal hash consistency. Keep source terms
  unchanged. Canonical constant sharing is permitted; general sharing-preserving
  copying and literal purge options remain outside scope.
- Exercise actual ordinary/prehashed flatmap and HAMT lookups for present and
  absent keys, including deep equal compound keys in distinct heap regions.
  Exercise the real arity predicate on values and all nine retained trap-fun
  literals, without invoking those funs or a BIF.
- Census all normal binary references: three originals and four references per
  copy generation. Compare actual atomic refcounts with all live owned headers.
  Retain every original and both copied graphs through exact worker join, then
  consume worker, startup-copy and original references once in that order.
- Reject size/equality stack allocation and growth while retaining the accepted
  first resize buffer. Reject startup/worker copy-factory capacity before new
  reference acquisition. Worker size/equality failures retain the completed
  copied graph, busy TSE, join owner and pending timer through terminal abort.
- Include all nine cases in the existing signed `time=call` grant selection.
  Run the focused group, then all 358 fixtures and three controls in a fresh
  SMP=2 rolling guest. Keep the 160 MiB disk: the previous run left 44482 free
  512-byte blocks, enough for this increment with margin. Keep policy, clock
  age and deadlines. Verify signed images, all stored payloads, exact bitmap
  and confirmed receipt-owned retirement between generations.

Success emits INFO `erts.values` through the common console. Independent log
capture/sinks, process-heap/message copying, general factory/off-heap cleanup,
managed scheduling, interpreter/BEAM execution and orderly OTP shutdown remain
open. See the [contract](../reference/erts-value-copy.md) and
[qualification](../reports/milestones/2026-12-03-erts-value-copy.md).

# Native math BIFs, floating results and ownership

`--native-math-bifs` follows [environment BIFs](erts-env-bifs.md). The complete
actual `erl_math.c` supplies all 24 math entry points; optional functions may not
silently select undefined implementations. Calls use a real unpublished Process,
actual small/big/float inputs and existing native
[floating-point setup](erts-platform-startup.md). This is component qualification;
managed Process publication and interpreter dispatch remain separate gates.

The native policy rejects nonfinite results as BADARITH and type errors as
BADARG. Finite underflow, including zero and subnormal results, remains valid.
The native `acos/1` and `asin/1` errno fallback checks EDOM; ERANGE alone must not
reject an already finite result. The original source's broader errno test remains
unchanged for nonnative platforms. A finite EDOM fallback can occur after actual
float allocation. That ordinary error retains its accepted Process fragment
through subsequent work and final cleanup; it is not an allocation rollback.

Stored host-math binary64 vectors cover all 24 entry points within eight ULPs.
Exact checks separately cover small and actual bignum conversion, overflow during
bignum-to-double conversion, subnormals, zero underflow and signed zero. Sticky
FP status does not turn a finite result into an exception. Actual native workers
start with the platform's fresh FP state, execute math using their own errno,
and retain independent FP/errno state across native synchronization and exact
join. This is functional isolation, not a threading-performance measurement.

One experiment retains its actual Process/plain fragment chain, input factory,
main lock and complete worker/TSE/join/timer owners. First/late float-allocation
rejection and worker termination retain every accepted prefix, FP state and errno
through terminal abort without replay or failing-stack cleanup. Byte observations
use accepted fragment storage poisoned before actual upstream initialization.
Normal read borrows end at exact join before actual pseudo-process plain-fragment
and lock cleanup. No generic off-heap, NIF, managed or physical-release authority
is added; kernel receipt-owned fixture retirement remains separate.

The original-provider control compiles the complete pinned source with one BIF
rename. It calls the real SDK asin and then forces ERANGE to exercise the original
condition, observing BADARITH after a finite float was allocated. The corrected
native provider accepts the same condition. Another controlled call forces EDOM
after real acos and preserves the late error and accepted fragment. These are
explicit errno controls, not claims that a particular SDK implementation naturally
sets errno for those exact operands.

The SDK contains strong C and weak Rust compiler-builtin math definitions.
Record actual link selection; do not assume one implementation from archive
order. The math-provider omission control removes every relevant object from
both SDK archives, so one provider cannot mask removal of the other. Neither
backend selection nor an unresolved-symbol count measures interpreter readiness.

INFO `erts.math.bifs` and `erts.math.control` preserve common-console severity/
log-ID framing after successful cleanup. Independent sinks, other numeric/BIF
families, managed execution, official interpreter/BEAM boot and orderly OTP
shutdown remain open.

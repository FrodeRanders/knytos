# P-384 and dependency qualification, 27 December 2026

**The dependency gate passed on the new graph.** This addresses the first
priority in the [26 December review](2026-12-26-security-review.md).
The rejected 209-package graph and its evidence remain intact. Production
trust stays disabled. See the [current ledger](../../reference/security-remediation.md)
for the remaining SEC-14 and production gates.

The subject is a working tree based on
`304569d9603d3101c4ee224ec10949726d6c1913`. The
[qualification record](evidence/2026-12-27-security-dependencies.json)
contains SHA-256 identities for the changed code, dependency inputs, fixtures
and tested images, the scanner report, commands and selected observations.
The guest manifests identify each build separately. Documentation, host
controls and the startup campaign runner changed during qualification.
The record omits private keys, plaintext profiles and full console logs.
The SHA-256 digest of each bundle manifest covers the runner's file-to-hash
map encoded as sorted, compact JSON. The service hashes identify the
specific TLS consumers within each bundle.

## What changed

The management server, operator CLI and Kafka/S3 TLS transport require
P-384 ephemeral key exchange, P-384/SHA-384 ECDSA signatures and
`TLS_AES_256_GCM_SHA384`. The connector's previous Ed25519 option is
disabled too. This is a restricted application profile. Deployments must
explicitly support it because the [TLS 1.3 baseline](https://www.rfc-editor.org/rfc/rfc9846.html#section-9.1)
alone does not ensure a match. Regenerate identities and CA material, enroll
the new leaves, and rebuild sealed resources. Kafka's `CHKAFP8` profile
rejects earlier versions even with valid digests.

The [management](../../reference/management-tls.md) and
[connector](../../reference/tls-client.md) adapters share erasing SHA-384
and HMAC-SHA-384 owners. The selected AES-256 round-key and GCM destructor
guards remain active. The selection leaves the entropy source, SHA-256
enrollment fingerprints, Ed25519 deployment signing, X25519 envelopes,
SigV4 and SCRAM-SHA-256 independent. It establishes no increase in measured
entropy or whole-system security strength.

## Dependency decision

The [unfiltered gate](../../reference/dependency-advisories.md) ran with
cargo-audit 0.22.2 and RustSec commit
`bc59f0e1a3b483937cc168f612e1fee83e0216ec` (1,691 entries).
The changed root lockfile has SHA-256
`a1d0c30aa6c2512c8c6c6a1413df4f902d38b474bc161d38ad4958214c502972`.
Both fresh scans reported 200 packages, zero advisory matches and zero
warnings, with exit status 0. All 12 gate controls passed, including the
four real-scanner cases. The notice case still needs the wrapper to reject
a warning returned with scanner exit 0.

The graph resolves a single `curve25519-dalek` 5.1.0 and `ecdsa` 0.17.1.
Restricting the pinned Embassy provider to P-384 ECDH and ECDSA removes
the earlier `ed25519-dalek` dependency and its second curve library.
The Embassy revision is unchanged. Earlier experiments with a newer provider
and mixed signatures are excluded from these results.

## Local execution

The full host wrapper exited 0. Its 100 passing Rust harness summaries
reported 1,486 passed, five ignored and one filtered. Python unittest
summaries covered 188 executions. A focused run including the transport
fixtures reported 460 passes. Counts overlap. The original OpenSSL offer
parser's expected rejection remains a separate control. Strict Clippy passed
for both kernel profiles and service targets on both architectures and for
the host CLI. Workspace formatting passed.

OpenSSL 4.1.1 and the independent Rustls client exercised both TLS roles.
Tests inspected the encoded ClientHello, negotiated suite and group, verified
mutual authentication and rejected the retired group and suite independently.
The Kafka encoder matched the independent version 8 fixture and rejected
the retained version 7 bytes. A single shared GCM test replaces two copies
of the same known-answer and tamper checks. The host and signed guest probe
both run it with AES-256. P-384 ECDH and ECDSA
controls cover the selected curve. Host harness output included existing
unused-import and unused-dependency warnings. The zero-warning result above
applies to the dependency scanner.

| QEMU campaign, four CPUs and fresh storage | AArch64 | x86-64 |
| --- | --- | --- |
| Security with signed probe | 19 passed | Intel 17 passed, AMD 17 passed |
| HTTPS, deployment ingress and DHCP | 20 passed, 21 host checks | 18 passed, 21 host checks |
| RustFS S3 PUT, HEAD, GET, DELETE | 20 passed | 18 passed |
| Kafka mTLS and SCRAM with leader interruption | 20 passed | Unqualified |
| Release minimal boot | Passed | Passed |

All test images reported zero failed and zero pending. Minimal images
reported boot validation only. The security probes ran the selected AES-GCM
and SHA/HMAC vectors. Kafka recorded a handshake transport error during
the broker interruption campaign and subsequently committed transactions
and passed. That observation alone does not establish a cause.

The final certificate campaign passed all four cases across AArch64 and
x86-64. The 32 date checks covered expired and future-dated leaves and
intermediates for each enrolled role and both management ports. Each
rejection had a matching native event and a healthy reader response.
Both guests also admitted a signed administrator upload before issuer expiry.
After the guest's observed UTC passed the issuer deadline, the host submitted
the last byte. The same connection reported expiry, returned zero application
bytes and left the policy at generation 1. A healthy reader verified the
unchanged policy on each architecture.

## Corrections and limits

The first host builds stopped on a temporary Rustls verification table
borrow and then on missing Embassy SHA-256 symbols in the enrollment path.
The CLI now uses a constant table. Fingerprints use the launch library's
SHA-256 directly. Both failures preceded the passing host runs.

The first certificate-validity campaign stopped before boot. Its AArch64
bundle lacked `sitas-user.elf` after minimal-image work. The startup runner
now builds the complete signed test bundle before selecting cached inputs.
This initial failure supplied no certificate observation.

On the next run the ARM cases and x86 leaf cases passed. All eight x86
issuer date checks passed before the host signer exited 1 on the first
policy output, before the live-upload check. Both architectures used
`session-ingress-1` in the same fixture directory. The original process
captured its stderr without printing it. A separate two-call control with
the development signer returned 0 and then 1 with `File exists` on the same
path. Each probe now has a fresh temporary directory. The regression test
requires four distinct, exclusively created outputs across two invocations.

These are local development-root checks. They do not establish trusted
time, protected enrollment or rollback, complete key erasure, physical
hardware behavior, peak stack headroom, performance or hosted enforcement.

## Rechecking the inputs

Run this from the repository root at the reviewed source state. The original
SHA-256 identities can also be compared with Git blobs after a path rename.

```sh
python3 - <<'PY'
import hashlib, json
from pathlib import Path
record = json.loads(Path("docs/reports/audits/evidence/2026-12-27-security-dependencies.json").read_text())
for name, expected in record["inputs_sha256"].items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest() != expected:
        raise SystemExit(f"changed input {name}")
print("Recorded input hashes match")
PY
```

For a fresh decision run the [advisory gate](../../reference/dependency-advisories.md)
and repeat the recorded tests. Run host Cargo invocations containing
`$REPO` outside the repository with that variable set to the absolute checkout.
Run each guest separately with its own storage. The Docker fixtures create
and tear down test volumes and require their local ports to be free.

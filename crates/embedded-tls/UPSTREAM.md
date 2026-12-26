# Knytos' embedded-tls source copy

This workspace member is copied from
[embassy-rs/embedded-tls](https://github.com/embassy-rs/embedded-tls/tree/6487c62bb084c33361822022e21836ddfd48388f),
revision `6487c62bb084c33361822022e21836ddfd48388f` (upstream version 0.19.0),
under the included Apache-2.0 LICENSE. The 52 source files, upstream README and
license are retained. The crate's own rustfmt configuration preserves upstream
formatting; `cargo fmt --all -- --check` includes this member.

Five source files implement the signature-offer corrections.

- `extensions/extension_data/signature_algorithms.rs`: validate a complete,
  nonempty, even-width vector; ignore complete unrecognized offers; retain
  first-preference order without duplicate storage. Known storage stays bounded.
  A separate predicate identifies schemes valid for TLS 1.3 handshake signatures.
- `extensions/extension_data/signature_algorithms_cert.rs`: use that same parser.
- `handshake/certificate_request.rs`: retain the server's recognized signature
  offers with its request context; reject missing/duplicate signature offers and
  trailing request bytes.
- `connection.rs`: both blocking and asynchronous paths check that the client's
  actual key scheme is valid for TLS 1.3 and was offered before emitting its
  certificate or signature.
- `handshake/certificate_verify.rs`: reject unknown and legacy certificate-only
  schemes when selected for a TLS 1.3 handshake signature.

Knytos also selects a single P-384 group. `config.rs` advertises secp384r1,
`handshake/client_hello.rs` emits the Embassy P-384 key share and
`handshake/server_hello.rs` accepts that group for ECDHE and retains the
selected cipher suite. `connection.rs` owns the matching secret and checks
the selection against the one suite offered before key derivation in both
connection paths. Knytos selects the upstream AES-256-GCM/SHA-384 suite.
The original file hashes in `UPSTREAM-SHA256.json` identify the source
before these local changes. Keep them unchanged when reviewing the patch.

Workspace lint adjustments remain in `lib.rs`, `handshake/client_hello.rs`
and `config.rs`. The workspace manifest exposes `rustpki`, P-384,
optional logging and host `std`. Default features are empty. Inactive
upstream branches such as P-256, Ed25519, RSA and hybrid exchange are
listed in `check-cfg`. Re-enabling a branch requires a new review of group
selection, key sizes, backend registration, advisories and target behavior.
The [Knytos profile](../../docs/reference/tls-client.md) governs this build.
The upstream README describes upstream capabilities.

Upstream's test/example dependency graph is not imported: its `all` crypto-driver
feature would conflict with Knytos' erasing SHA/GCM registrations. The
upstream unit-test driver and example branches remain unmodified source but
are not test targets in this manifest. Knytos' production-parser harness
(`scripts/tests/test-tls-signature-lists.py`) imports the actual offer, selected
signature, CertificateRequest/extension, buffer and parse modules, with an isolated old-parser rejection
control. The host service suite exercises the complete production TLS client
against OpenSSL, including client authentication and rejection. Bundled target
builds retain the existing driver/ownership guards.

The [investigation](../../docs/reports/audits/2026-11-01-tls-signature-offers.md)
records the original wire capture, tool-version distinction and qualification.
If upstream accepts an equivalent fix, compare the complete source change before
replacing this copy with another reviewed pin; rerun parser, interop, advisory
and target checks. Do not edit Cargo's shared checkout to apply this patch.

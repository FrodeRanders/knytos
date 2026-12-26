# Knytos security review, 26 December 2026

**Keep production trust disabled.** The current dependency
gate fails. The development images pass the selected host, security and
minimal-boot checks. All five guests explicitly report public fixture trust.
They supply no production enrollment or hardware assurance.

The subject is clean Git revision
`304569d9603d3101c4ee224ec10949726d6c1913`. This is a fresh assessment
of defensive controls, dependency policy, build and test coverage, resource
accounting inputs and evidence provenance. It does not claim exhaustive
vulnerability discovery, a line-by-line review of all kernel callers, a review
of every guest port, or independent certification of the 38 historical findings.
No kernel policy, dependency version, production credential or runtime code was
changed for this review.

## Decisions and priorities

| Priority | Decision | Evidence needed to change it |
| --- | --- | --- |
| 1. Build inputs, SEC-14 | Block release on the rejected dependency graph. | Update both dependency paths and the yanked package, then pass the unfiltered gate and requalify consumers on the new lockfile. |
| 2. Production identity and time, SEC-04/08/09/10/15 | Keep development trust explicit. Cluster authentication and security time remain open. | Protected installation and rollback handling, enrolled and revocable node identities, authenticated time with freshness and restart rules, credential custody and rotation. |
| 3. Resource and cleanup guarantees, SEC-06/07/18 | Keep aggregate gates I, C, P and M open. | Reconcile the current resource inventory, qualify actual cleanup callers and retained owners, then run the combined progress and recovery matrix. |
| 4. Historical assurance | Preserve the original records and reuse individual claims only with their revision and scope. | Retrieve the recorded bytes by digest where possible. Rerun a control for a present-tense claim. |

The [finding ledger](../../reference/security-remediation.md) remains the
disposition register. Prior corrections retain their documented scope. No
historical incident closes on the strength of a passing repeat.

## Dependency decision

The prescribed scanner rejected the 209-package root lockfile on a fresh
registry and RustSec update. The database had 1,691 entries at
`bc59f0e1a3b483937cc168f612e1fee83e0216ec`. The two scanner matches
refer to **one** [RustSec advisory](https://rustsec.org/advisories/RUSTSEC-2026-0620.html).
Its upstream scope is backend-specific. The complete-lockfile rule applies
independently of target selection. This review establishes no execution of
the affected backend in a particular guest.

| Locked package | Dependency path in this revision | Targeted Cargo dry run |
| --- | --- | --- |
| `curve25519-dalek` 5.0.0 | `knytos-launch` directly and through `x25519-dalek` | Selects 5.1.0 |
| `curve25519-dalek` 4.1.3 | `knytos-services` enables the Embassy provider's Ed25519 feature, which pulls `ed25519-dalek` 2.2.0 | Remains selected |
| `ecdsa` 0.17.0, yanked | Embassy, `p256` and `p384` | Selects 0.17.1 |

The local 0.23.0 scanner was rejected before scanning, exit 2. Installing
the pinned 0.22.2 in an isolated directory and selecting it on PATH produced
the actual gate rejection, exit 1. [The receipt](evidence/2026-12-26-security-review/review.json)
records the policy, versions, package results, database identity, raw report
digest and dry-run output. The root lockfile SHA-256 was
`7bf0f8f93a16e528bb15655f0ae205ac84ecc6a808362e4c2982b089cabf010a`.
The [update sequence](../../reference/dependency-advisories.md#remediation-and-acceptance)
keeps the existing policy and tests. The pinned Embassy provider at
`822a76ea91f2c0885c6eb0c65fe91181e31133e1` requests major version 2 of
`ed25519-dalek`. Changing the direct 5.x resolution cannot satisfy the
second path.

Both tracked CI workflows invoke the complete-lockfile check. Hosted execution,
branch protection and upstream release provenance were outside this local
review. The Sitas snapshot passed `scripts/resolve-dependencies.py --check`.
The Cargo advisory scan covers the root Rust graph. It gives no equivalent
assurance for firmware, external C inputs, guest runtimes or their toolchains.

## Fresh execution

The [capture directory](evidence/2026-12-26-security-review/) contains the
five original boot manifests and compressed serial captures, normalized host
logs, selected build results, resource inventories, inputs, commands and
a SHA-256 ledger. Each guest manifest records a clean tree, four CPUs,
initial disk, kernel, bundle, boot image and emulator arguments. Kernel bytes
were checked against both the run manifest and serial-side kernel digest at
capture. Instance disks and signing roots were fresh. Private keys, disks,
kernels and raw compiler dumps are excluded.

The host was Darwin 27.3.0 arm64 with Rust nightly 2026-11-14 and QEMU 11.2.0.
Each guest had a 180-second outer limit. Clocks below are guest serial times
at the result line. Host builds and guest runs could overlap. No latency
comparison or throughput threshold is inferred.

| Image and emulator | Result | Guest seconds | Kernel SHA-256 prefix |
| --- | --- | ---: | --- |
| ARM SMMUv3, debug security | 19 passed, 0 failed, 0 pending | 90.713896 | `5d8b40bca5aa` |
| x86 Intel VT-d, debug security | 17 passed, 0 failed, 0 pending | 101.705003 | `98c98b127171` |
| x86 AMD-Vi, debug security | 17 passed, 0 failed, 0 pending | 102.023943 | `7d1ecefdecef` |
| ARM SMMUv3, release minimal | Boot validation, local storage ready and services submitted | 3.921479 | `44522e688447` |
| x86 Intel VT-d, release minimal | Boot validation, local storage ready and services submitted | 3.769027 | `719daa93ed3f` |

Both minimal bundles omit the security probe and produced no regression verdict.
These checks establish operational initialization through service submission.
They do not establish that every service stays healthy.

The first host run stopped with six errors after sandbox DNS failures during
dependency resolution. The repeat with registry access completed the same
wrapper at exit 0. Its 100 Rust harness summaries report 1,487 passed,
five ignored, one filtered and zero failed. Python unittest summaries
total 187 test executions. Counts include repeated harnesses. The signing
tool's self-test also passed. All four kernel Clippy checks with warnings
denied (ARM and x86, ACPI with and without kernel tests) and the workspace
format check passed. The compiler's development-trust build warning remains
visible. These four checks do not represent the entire hosted CI matrix.

### What the controls establish

| Area | Observed in the fresh run | Limit |
| --- | --- | --- |
| Launch, capability and IPC | Signed handoff, deployment registry reservation and rejection, controller denials on the reply CQ, retired policy fencing at generation 2 and hidden resource handoff checks | Development authority only. This does not provision trusted production roots. |
| Mapping, stack, device and root lifetime | The loader, loan revocation, mapping rollback, root recovery registry, stack retirement and caller-backing tests ran. Original sponsorship survived close until physical release in the tested TCP/IP and RNG paths. | Local fault controls cover selected phases. Neither general recovery nor physical device reset is established. |
| Network and service progress | The native probe reported queue deadline handling, held requests beside healthy replies, slot recovery, entropy rollover, socket closure and cancellation traffic retirement. | Finite probes do not establish fairness under sustained multi-principal load. |
| Persistence and management | Host tests rejected corrupt or incomplete Raft pairs and invalid signed control input. Credential tests rejected expiry and clock rollback and exercised enrollment removal. | Controller tests and guest storage bootstrap give no power-loss, protected-time or full rotation guarantee. |
| Key handling | Host checks exercised erasure of partial reads, failed normalization and successful input. Guest known-answer and rejection controls ran. | No claim about all copies, forced termination, external custody or hardware behavior. |

## Resource and cleanup coverage

The [new compiler inventory](evidence/2026-12-26-security-review/resources.json.gz)
was generated from both headless minimal ACPI kernels using the corresponding
minimal service bundles. It covers 628 kernel Rust files. Of the 592 paths
listed in the [November 4 inventory](2026-11-04-resource-inventory.md),
337 still match their recorded SHA-256, 255 differ and 36 additional paths
are present. The comparison is by recorded path and bytes.

| Scope | Function bodies | Calls | Selected occurrences | Coalesced records |
| --- | ---: | ---: | ---: | ---: |
| ARM | 5,652 | 24,799 | 3,119 | 2,541 |
| x86 | 5,895 | 25,665 | 3,167 | 2,595 |

The union contains 2,786 records with source spans and body origins.
2,350 appear in both profiles, 191 only on ARM and 245 only on x86.
There are 282 explicit drops, 1,756 implicit drops and 748 other records.
The extractor sees primary-crate MIR, including unused bodies, constructors
and clones. These numbers measure review scope. They do not measure executed
allocations, new findings or progress since the earlier Q3 review.

The policy reader evaluated all 24 pools for the default, larger, two
deployment campaign and ERTS kernel policies. For the default, 19 byte
ceilings sum to 215,744,512 bytes total and 161,808,384 ordinary. Relative
to the [November 5 default](2026-11-05-q4-capacity-baseline.md), scratch
and mapping node limits each increased by 131,072 total bytes. Mailbox
and completion queues are reported separately. At the observed 374 MiB
ARM and 359 MiB x86 security-guest usable memory, the default formula
provides an 8 MiB initial heap and 64 MiB reserve. Independent limits can
overlap and need not be jointly reachable. Adding them cannot establish
either exhaustion or adequate headroom. No limit changes follow from this sum.

## Implementation and verification plan

1. **Restore the dependency gate first.** Review the shared provider pins
   in [services](../../../crates/knytos-services/Cargo.toml) and
   [management TLS](../../../crates/knytos-management-tls/Cargo.toml) together
   with [launch](../../../crates/knytos-launch/Cargo.toml). Preserve the
   supported algorithms, no-std builds and secret-state controls. Require
   the updated graph and both architecture results in one review.
2. **Separate production provisioning from development trust.** Follow the
   [trust installation contract](../../reference/bootstrap-trust-policy.md).
   Bind signed launch and management enrollment to protected installed keys
   and rollback-resistant state. Require rejection of fixture credentials,
   stale installed revisions and revoked credentials across restart before
   enabling any production selector. Repeat rotation on ARM and x86.
3. **Give cluster authorization and time explicit owners.** In
   `knytos-protocol-disco`, `knytos-protocol-msg`, `relmsg_transport` and
   `cluster_ingress`, separate discovery hints from enrolled peer identity.
   Use an established authenticated transport with cluster, role and session
   binding. Require revocation and restart checks. In `knytos-protocol-time`
   and the time service, represent authenticated provenance, freshness and
   uncertainty separately from operational UTC. Require management and
   deployment admission to reject unusable security time and exercise
   loss, rollback and restart. Keep the two changes independently reviewable.
4. **Resume Q4 and Q5 on current sources.** Reconcile each changed allocation
   family with the [24-pool checklist](../../reference/metadata-admission.md)
   and the existing Q3 owner assignments. Include allocator overhead, weak
   retention, quarantine and replacement overlap. For each
   [C01–C18 family](../../reference/cleanup-recovery.md#receipt-coverage-map),
   check enclosing guards, IRQ state, containing destructor, exact generation,
   original charges and the phase that permits continuation. Record supported
   exclusions as well as missing proof. Keep device recovery, reserved cleanup
   capacity and the [combined Q6–Q8 matrix](../../reference/security-closure-plan.md#combined-acceptance-matrix)
   behind their existing prerequisites. The five guest runs above are separate
   from that matrix.
5. **Account for the expanded scope.** Since the November 22 archive checkpoint
   `26143643`, the diff includes 437 files under `ports/`, 24 under
   `crates/catten` and eight under `crates/knytos-services`. Register the
   external source identities, build profiles, artifact limits, ABI and
   shutdown obligations for each supported guest and review those profiles
   separately. The minimal kernel inventory cannot stand in for guest coverage.

## Historical evidence

The [Git comparison](evidence/2026-12-26-security-review/archive.json.gz)
uses full first-parent history. At the subject revision the 599 tracked
files comprised 324 Markdown reports, one index, 262 files under
`evidence/` and 12 other sidecars.
The comparison covers committed files only.

| Comparison | Result |
| --- | --- |
| Rename merge `c1647497` against its first parent `64f6e050` | 122 evidence files and eight other sidecars changed at the merge |
| Subject against that parent | 231 non-Markdown files changed, 20 remained byte-identical and 23 were added. Later edits are included. |
| JSON inventory | All 248 parsed. 236 contain recognized repository path/digest pairs. 141 of those pair sets changed since the path first appeared. |
| First publication | 16,367 matched, 203 differed and 169 paths were absent. All recognized pairs matched in 149 JSON documents. |
| Subject | 9,599 matched, 6,368 differed and 772 paths were absent. No document with recognized pairs matched in full. |

The checker counts distinct path/SHA-256 pairs per JSON document when
the key starts with a tracked repository root entry. It compares each
document's version with its corresponding tree at first addition on the
first-parent history, then at the subject. It does not assume the first
addition was the experiment's exact revision. Historical comparisons,
uncommitted source inputs, renames and revisions of the reports themselves
can all produce differences. Isolated hashes, external inputs and build
artifact names without repository paths are outside this check.

Of 63 recognized references **within** the audit archive, 16 still match.
All 47 differences were recoverable from the referring document's first
tree. They cover 43 Markdown references, a JSON file and three Embassy
probe inputs. The 46 distinct recovered blobs were independently hashed.
This restores the referenced bytes for inspection. It does not reconstruct
missing external captures or evidence of current behavior.

## Replay

From the repository root with full Git history, run

```sh
review=docs/reports/audits/evidence/2026-12-26-security-review
python3 -B "$review/replay.py"
```

This checks the frozen bundle, including the recorded failed gate, verifies
659 distinct input hashes against the subject Git tree and recomputes
the historical inventory. It creates a temporary directory
to check recovery. To retain copies, supply a **new** directory to
`python3 -B "$review/archive.py" --recover NEW_DIRECTORY`. Files use their
verified SHA-256 as names. The `recoverable` entries map them to the
referring document, Git object and original path. No historical path is
overwritten. The manifest contains the original build and campaign commands.
Use fresh instance names and output directories for new executions.

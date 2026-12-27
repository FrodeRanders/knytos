//! Complete boot selection and serialized installation ordering.
//!
//! The trusted platform adapter must authenticate staging/administration and
//! provide protected storage with the semantics of `ProtectedStore`. The `nv`
//! adapter implements slot/counter ordering. Native TPM transport, authenticated
//! boot integration and the production boot selector remain separate work.

pub mod handoff;
pub mod nv;
pub mod tpm2;

use core::marker::PhantomData;

use super::signed_policy::{
    self,
    BootstrapKey,
    PolicyError,
    PolicyExpectation,
    VerifiedBootPolicy,
};
use crate::sha256;

pub const ENCODED_LEN: usize = 512;
const MAGIC: &[u8; 8] = b"CBINST01";
const POLICY_START: usize = 48;
const POLICY_END: usize = POLICY_START + signed_policy::ENCODED_LEN;
const ARTIFACTS_START: usize = POLICY_END;
const MANAGEMENT_TAG: usize = ARTIFACTS_START + 3 * 32;
const MANAGEMENT_DIGEST: usize = MANAGEMENT_TAG + 8;
const _: () = assert!(MANAGEMENT_DIGEST + 32 == ENCODED_LEN);
const CONTEXT: &[u8] = b"Knytos complete boot installation v1\0";
pub type Record = [u8; ENCODED_LEN];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Storage,
    InvalidNvIndex,
    TpmMalformedResponse,
    TpmResponse(u32),
    MissingInstallation,
    AlreadyEnrolled,
    MalformedRecord,
    EmptyArtifact,
    Policy(PolicyError),
    RevisionExhausted,
    Conflict,
    CommitRejected,
    CommitUncertain,
    Blocked,
    ArtifactMismatch,
}

impl From<PolicyError> for Error {
    fn from(error: PolicyError) -> Self {
        Self::Policy(error)
    }
}

/// These are the exact immutable staged bytes approved by the installer, or
/// measurements of the authenticated boot chain. Include the final signed EFI
/// loader and final enrolled configuration. Hashing alone cannot authenticate them.
pub struct BootArtifacts<'a> {
    pub loader: &'a [u8],
    pub configuration: &'a [u8],
    pub kernel: &'a [u8],
    pub management: Option<&'a [u8]>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Digests {
    executable: [[u8; 32]; 3],
    management: Option<[u8; 32]>,
}

impl BootArtifacts<'_> {
    fn measure(&self) -> Result<Digests, Error> {
        if [self.loader, self.configuration, self.kernel].iter().any(|b| b.is_empty())
            || self.management.is_some_and(<[u8]>::is_empty)
        {
            return Err(Error::EmptyArtifact);
        }
        Ok(Digests {
            executable: [
                sha256::digest(self.loader),
                sha256::digest(self.configuration),
                sha256::digest(self.kernel),
            ],
            management: self.management.map(sha256::digest),
        })
    }
}

#[derive(Clone, Copy)]
struct Selection {
    record: Record,
    policy: VerifiedBootPolicy,
    artifacts: Digests,
}

impl Selection {
    fn decode(record: Record, bootstrap: &BootstrapKey, cluster: &[u8; 32]) -> Result<Self, Error> {
        if &record[..8] != MAGIC {
            return Err(Error::MalformedRecord);
        }
        let revision = u64::from_le_bytes(record[8..16].try_into().unwrap());
        if revision == 0
            || (revision == 1) != (record[16..48] == [0; 32])
            || record[MANAGEMENT_TAG] > 1
            || record[MANAGEMENT_TAG + 1..MANAGEMENT_DIGEST] != [0; 7]
            || (record[MANAGEMENT_TAG] == 0 && record[MANAGEMENT_DIGEST..] != [0; 32])
        {
            return Err(Error::MalformedRecord);
        }
        let bytes = &record[POLICY_START..POLICY_END];
        let public = super::AdmissionTrust::decode(
            &bytes[signed_policy::HEADER_LEN..signed_policy::SIGNATURE_OFFSET],
        )
        .ok_or(Error::MalformedRecord)?;
        let expected =
            PolicyExpectation::installed(public.sequence, signed_policy::signature_digest(bytes)?)?;
        let policy = signed_policy::verify_for_boot(bytes, bootstrap, cluster, &expected)?;
        let artifacts = Digests {
            executable: core::array::from_fn(|i| {
                record[ARTIFACTS_START + i * 32..ARTIFACTS_START + (i + 1) * 32].try_into().unwrap()
            }),
            management: if record[MANAGEMENT_TAG] == 1 {
                Some(record[MANAGEMENT_DIGEST..].try_into().unwrap())
            } else {
                None
            },
        };
        Ok(Self {
            record,
            policy,
            artifacts,
        })
    }

    fn revision(&self) -> u64 {
        u64::from_le_bytes(self.record[8..16].try_into().unwrap())
    }
}

/// Identity for protected storage and custody policy. Covers all 512 bytes,
/// including the installation predecessor, signed policy and resource presence.
pub fn record_digest(record: &Record) -> [u8; 32] {
    let mut hash = sha256::Sha256::new();
    hash.update(CONTEXT);
    hash.update(record);
    hash.finalize()
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CommitOutcome {
    Confirmed,
    Conflict,
    Rejected,
    Uncertain,
}

/// Trusted adapter boundary. The owner must hold an exclusive installation/boot
/// fence for the entire Session and SelectedBoot borrow. Independent writers
/// must obey that fence. The compare/exchange still checks the exact old bytes.
///
/// `read_resolved` must return only after earlier uncertain writers have settled
/// or been fenced, and must reject unreadable/corrupt state. None means authorized
/// never-enrolled state, never an erased or missing installed record. State must
/// resist rollback outside this module. `Confirmed` means the complete new record
/// is durably installed. Power loss may select the whole old or new record, never
/// a prefix. A failed/uncertain write cannot be reported as confirmed.
/// Implementations must also authorize enrollment, updates and recovery.
pub trait ProtectedStore {
    fn read_resolved(&mut self) -> Result<Option<Record>, Error>;
    fn compare_exchange(
        &mut self,
        expected: Option<&Record>,
        replacement: &Record,
    ) -> CommitOutcome;
}

pub enum OpenMode {
    Installed,
    Enrollment {
        minimum_policy_sequence: u64,
    },
}

/// All state and the backend fence remain borrowed until this session ends.
pub struct Session<'a, B: ProtectedStore> {
    backend: &'a mut B,
    bootstrap: &'a BootstrapKey,
    cluster: [u8; 32],
    current: Option<Selection>,
    expectation: PolicyExpectation,
    blocked: bool,
}

/// An authenticated policy plus a proposed complete selection, with exact old
/// bytes captured for compare/exchange. Preparation supplies no boot receipt.
#[must_use]
pub struct PreparedInstallation {
    expected: Option<Record>,
    replacement: Record,
}

/// A borrowed selection checked against installed state. The adapter retains
/// its fence through measurement, custody acquisition and authority publication.
/// This public-data receipt contains no private key and provides no custody.
///
/// The session cannot prepare an update while the selected boot is in use.
///
/// ```compile_fail
/// use knytos_launch::trust::installation::{BootArtifacts, ProtectedStore, Session};
/// fn update_during_boot<'a, B: ProtectedStore>(
///     session: &'a mut Session<'_, B>,
///     artifacts: &'a BootArtifacts<'a>,
///     policy: &[u8],
/// ) {
///     let selected = session.select(artifacts).unwrap();
///     let _update = session.prepare(policy, artifacts);
///     let _digest = selected.installation_digest();
/// }
/// ```
#[must_use]
pub struct SelectedBoot<'a> {
    record: &'a Record,
    policy: VerifiedBootPolicy,
    digest: [u8; 32],
    artifacts: &'a BootArtifacts<'a>,
    _fence: PhantomData<&'a mut ()>,
}
impl SelectedBoot<'_> {
    /// Exact public installed record, borrowed behind the same boot fence.
    /// Copying these bytes does not authenticate another boot or provide custody.
    pub fn installation_record(&self) -> &Record {
        self.record
    }

    pub fn policy(&self) -> &VerifiedBootPolicy {
        &self.policy
    }

    pub fn artifacts(&self) -> &BootArtifacts<'_> {
        self.artifacts
    }

    pub fn installation_digest(&self) -> [u8; 32] {
        self.digest
    }
}

impl<'a, B: ProtectedStore> Session<'a, B> {
    pub fn open(
        backend: &'a mut B,
        bootstrap: &'a BootstrapKey,
        cluster: [u8; 32],
        mode: OpenMode,
    ) -> Result<Self, Error> {
        let current = backend
            .read_resolved()?
            .map(|record| Selection::decode(record, bootstrap, &cluster))
            .transpose()?;
        let expectation = match (&current, mode) {
            (Some(current), OpenMode::Installed) => PolicyExpectation::installed(
                current.policy.policy().public().sequence,
                current.policy.digest(),
            )?,
            (None, OpenMode::Installed) => return Err(Error::MissingInstallation),
            (
                Some(_),
                OpenMode::Enrollment {
                    ..
                },
            ) => return Err(Error::AlreadyEnrolled),
            (
                None,
                OpenMode::Enrollment {
                    minimum_policy_sequence,
                },
            ) => PolicyExpectation::enrollment(minimum_policy_sequence)?,
        };
        Ok(Self {
            backend,
            bootstrap,
            cluster,
            current,
            expectation,
            blocked: false,
        })
    }

    pub fn prepare(
        &self,
        policy: &[u8],
        artifacts: &BootArtifacts<'_>,
    ) -> Result<PreparedInstallation, Error> {
        if self.blocked {
            return Err(Error::Blocked);
        }
        signed_policy::verify(policy, self.bootstrap, &self.cluster, &self.expectation)?;
        let digests = artifacts.measure()?;
        let revision = match self.current {
            Some(current) => current.revision().checked_add(1).ok_or(Error::RevisionExhausted)?,
            None => 1,
        };
        let mut replacement = [0; ENCODED_LEN];
        replacement[..8].copy_from_slice(MAGIC);
        replacement[8..16].copy_from_slice(&revision.to_le_bytes());
        if let Some(current) = &self.current {
            replacement[16..48].copy_from_slice(&record_digest(&current.record));
        }
        replacement[POLICY_START..POLICY_END].copy_from_slice(policy);
        for (i, digest) in digests.executable.iter().enumerate() {
            replacement[ARTIFACTS_START + i * 32..ARTIFACTS_START + (i + 1) * 32]
                .copy_from_slice(digest);
        }
        if let Some(digest) = digests.management {
            replacement[MANAGEMENT_TAG] = 1;
            replacement[MANAGEMENT_DIGEST..].copy_from_slice(&digest);
        }
        Ok(PreparedInstallation {
            expected: self.current.map(|current| current.record),
            replacement,
        })
    }

    pub fn commit(&mut self, prepared: PreparedInstallation) -> Result<[u8; 32], Error> {
        if self.blocked {
            return Err(Error::Blocked);
        }
        if self.current.map(|current| current.record) != prepared.expected {
            return Err(Error::Conflict);
        }
        // Revalidate against this session's anchor/cluster, even if preparation
        // came from another session that observed identical storage bytes.
        let candidate = Selection::decode(prepared.replacement, self.bootstrap, &self.cluster)?;
        signed_policy::verify(
            &candidate.record[POLICY_START..POLICY_END],
            self.bootstrap,
            &self.cluster,
            &self.expectation,
        )?;
        match self.backend.compare_exchange(prepared.expected.as_ref(), &candidate.record) {
            CommitOutcome::Confirmed => {
                self.expectation = PolicyExpectation::installed(
                    candidate.policy.policy().public().sequence,
                    candidate.policy.digest(),
                )?;
                self.current = Some(candidate);
                Ok(record_digest(&candidate.record))
            }
            CommitOutcome::Rejected => Err(Error::CommitRejected),
            CommitOutcome::Conflict => {
                self.blocked = true;
                Err(Error::Conflict)
            }
            CommitOutcome::Uncertain => {
                self.blocked = true;
                Err(Error::CommitUncertain)
            }
        }
    }

    pub fn select<'s>(
        &'s mut self,
        artifacts: &'s BootArtifacts<'s>,
    ) -> Result<SelectedBoot<'s>, Error> {
        if self.blocked {
            return Err(Error::Blocked);
        }
        let current = self.current.as_ref().ok_or(Error::MissingInstallation)?;
        if current.artifacts != artifacts.measure()? {
            return Err(Error::ArtifactMismatch);
        }
        Ok(SelectedBoot {
            record: &current.record,
            policy: current.policy,
            digest: record_digest(&current.record),
            artifacts,
            _fence: PhantomData,
        })
    }
}

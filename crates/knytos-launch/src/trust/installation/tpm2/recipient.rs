//! Signed release enrollment and one-shot policy-only TPM recipient use.
//! The transport must already be bound to the trusted TPM. This adapter does
//! not authenticate a physical channel or encrypt TPM command parameters.
use core::mem::ManuallyDrop;

use ed25519_compact::{
    PublicKey,
    Signature,
};
use zeroize::{
    Zeroize,
    Zeroizing,
};

use super::{
    Fields,
    NO_SESSIONS,
    PASSWORD_SESSION,
    RESPONSE_CAPACITY,
    ReadOnlyNv,
    SESSIONS,
    SHA256,
    SubmitCommand,
    fence::FencedNv,
    header,
    validate,
};
use crate::{
    management::{
        sealed,
        sealed::PreparedProfile,
    },
    operations,
    sha256,
    trust::{
        AdmissionTrust,
        installation::{
            self,
            Error,
            Record,
            nv::NvStore,
        },
        signed_policy::BootstrapKey,
    },
};

pub const ENROLLMENT_LEN: usize = 256;
pub const PERSISTENT_OBJECT: u32 = 0x81000040;
pub const MAX_COMMAND: usize = 105;
const _: () = assert!(core::mem::size_of::<Record>() == 16 * 32);
const CONTEXT: &[u8] = b"Knytos TPM recipient release enrollment v1\0";
#[cfg(test)]
#[path = "recipient_tests.rs"]
mod tests;
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ReleaseError {
    Enrollment,
    Signature,
    Selection,
    Object,
    Recipient,
    Management(sealed::Error),
    State(Error),
}
impl From<Error> for ReleaseError {
    fn from(e: Error) -> Self {
        Self::State(e)
    }
}
pub struct VerifiedEnrollment {
    counter: u64,
    installation: [u8; 32],
    pcrs: [u8; 64],
    policy: [u8; 32],
    name: [u8; 34],
}
pub fn encode_unsigned(
    record: &Record,
    counter: u64,
    pcrs: &[u8; 64],
    policy: &[u8; 32],
    name: &[u8; 34],
) -> Result<[u8; ENROLLMENT_LEN], ReleaseError> {
    let mut bytes = [0; ENROLLMENT_LEN];
    bytes[..8].copy_from_slice(b"CBRKEY01");
    bytes[8..40].copy_from_slice(&installation::record_digest(record));
    bytes[40..48].copy_from_slice(&counter.to_le_bytes());
    bytes[48..112].copy_from_slice(pcrs);
    bytes[112..144].copy_from_slice(policy);
    bytes[144..178].copy_from_slice(name);
    signature_digest(&bytes)?;
    Ok(bytes)
}
pub fn signature_digest(bytes: &[u8]) -> Result<[u8; 32], ReleaseError> {
    if bytes.len() != ENROLLMENT_LEN
        || &bytes[..8] != b"CBRKEY01"
        || bytes[178..192] != [0; 14]
        || bytes[8..40] == [0; 32]
        || bytes[40..48] == [0; 8]
        || bytes[112..144] == [0; 32]
        || bytes[144..146] != SHA256.to_be_bytes()
    {
        return Err(ReleaseError::Enrollment);
    }
    let mut hash = sha256::Sha256::new();
    hash.update(CONTEXT);
    hash.update(&bytes[..192]);
    Ok(hash.finalize())
}
pub fn verify_enrollment(
    bytes: &[u8],
    bootstrap: &[u8; 32],
    installation: [u8; 32],
    counter: u64,
) -> Result<VerifiedEnrollment, ReleaseError> {
    let digest = signature_digest(bytes)?;
    BootstrapKey::new(*bootstrap).map_err(|_| ReleaseError::Signature)?;
    let signature = Signature::from_slice(&bytes[192..]).map_err(|_| ReleaseError::Signature)?;
    PublicKey::new(*bootstrap).verify(digest, &signature).map_err(|_| ReleaseError::Signature)?;
    let expected = u64::from_le_bytes(bytes[40..48].try_into().unwrap());
    if expected != counter || bytes[8..40] != installation {
        return Err(ReleaseError::Selection);
    }
    Ok(VerifiedEnrollment {
        counter: expected,
        installation,
        pcrs: bytes[48..112].try_into().unwrap(),
        policy: bytes[112..144].try_into().unwrap(),
        name: bytes[144..178].try_into().unwrap(),
    })
}
/// A complete captured NV state; it is not itself authenticated boot policy.
pub struct InstalledSnapshot {
    counter: u64,
    slot: usize,
    record: Record,
}
impl InstalledSnapshot {
    pub fn counter(&self) -> u64 {
        self.counter
    }

    pub fn record(&self) -> &Record {
        &self.record
    }
}
impl<S: SubmitCommand> FencedNv<'_, S> {
    pub fn installed_snapshot(&mut self) -> Result<InstalledSnapshot, Error> {
        let result = (|| {
            let mut store = NvStore::installed(&mut *self)?;
            let snapshot = store.snapshot()?;
            Ok(InstalledSnapshot {
                counter: snapshot.counter,
                slot: snapshot.active.ok_or(Error::MissingInstallation)?,
                record: snapshot.record.ok_or(Error::MissingInstallation)?,
            })
        })();
        if result.is_err() {
            self.blocked = true;
        }
        result
    }
}
// TPM session ownership belongs at this hardware ABI boundary. Handles are
// adopted only from a fully validated StartAuthSession response, once, and
// consumed by one FlushContext. Persistent objects are borrowed, not unloaded.
struct PolicySession(u32);
enum Phase {
    Unstarted,
    StartSubmitted,
    Live(PolicySession),
    Flushing(PolicySession),
    Complete,
}
struct Operation<'f, 'a, S: SubmitCommand> {
    fence: &'f mut FencedNv<'a, S>,
    phase: Phase,
    key: Zeroizing<[u8; 32]>,
    last_command: u32,
}
pub struct ReleaseFailure<'f, 'a, S: SubmitCommand> {
    _owner: ManuallyDrop<Operation<'f, 'a, S>>,
    error: ReleaseError,
}
impl<S: SubmitCommand> ReleaseFailure<'_, '_, S> {
    pub fn error(&self) -> ReleaseError {
        self.error
    }

    pub fn command_code(&self) -> u32 {
        self._owner.last_command
    }
}
pub struct ReleasedRecipient<'f, 'a, S: SubmitCommand> {
    fence: &'f mut FencedNv<'a, S>,
    key: Zeroizing<[u8; 32]>,
}
pub struct ReleasedManagement<'f, 'a, S: SubmitCommand> {
    _fence: &'f mut FencedNv<'a, S>,
    _profile: PreparedProfile,
}
impl<'f, 'a, S: SubmitCommand> ReleasedRecipient<'f, 'a, S> {
    pub fn open_management(
        self,
        resource: &[u8],
        trust: &AdmissionTrust,
    ) -> Result<ReleasedManagement<'f, 'a, S>, ReleaseError> {
        if operations::recipient_public_key(&self.key).map_err(|_| ReleaseError::Recipient)?
            != trust.recipient_key
        {
            return Err(ReleaseError::Recipient);
        }
        let profile = sealed::open(resource, trust, &self.key).map_err(ReleaseError::Management)?;
        let Self {
            fence,
            key,
        } = self;
        drop(key);
        Ok(ReleasedManagement {
            _fence: fence,
            _profile: profile,
        })
    }
}
impl<'a, S: SubmitCommand> FencedNv<'a, S> {
    pub fn release_recipient<'f>(
        &'f mut self,
        enrollment: &VerifiedEnrollment,
        snapshot: &InstalledSnapshot,
    ) -> Result<ReleasedRecipient<'f, 'a, S>, ReleaseFailure<'f, 'a, S>> {
        let mut operation = Operation {
            fence: self,
            phase: Phase::Unstarted,
            key: Zeroizing::new([0; 32]),
            last_command: 0,
        };
        let result = (|| {
            if operation.fence.blocked || operation.fence.release_started {
                return Err(Error::Blocked.into());
            }
            operation.fence.release_started = true;
            if enrollment.counter != snapshot.counter
                || enrollment.installation != installation::record_digest(&snapshot.record)
            {
                return Err(ReleaseError::Selection);
            }
            operation.run(enrollment, snapshot)
        })();
        match result {
            Ok(()) => Ok(ReleasedRecipient {
                fence: operation.fence,
                key: operation.key,
            }),
            Err(error) => {
                operation.fence.blocked = true;
                operation.key.zeroize();
                Err(ReleaseFailure {
                    _owner: ManuallyDrop::new(operation),
                    error,
                })
            }
        }
    }
}
fn submit<S: SubmitCommand, T>(
    reader: &mut ReadOnlyNv<'_, S>,
    command: &[u8],
    tag: u16,
    parse: impl FnOnce(&[u8]) -> Result<T, ReleaseError>,
) -> Result<T, ReleaseError> {
    let mut response = Zeroizing::new([0; RESPONSE_CAPACITY]);
    let n = reader.transport.submit(command, &mut *response)?;
    parse(validate(&response[..], n, tag)?)
}
fn empty(body: &[u8]) -> Result<(), ReleaseError> {
    if body.is_empty() {
        Ok(())
    } else {
        Err(Error::TpmMalformedResponse.into())
    }
}
fn password_empty(body: &[u8]) -> Result<(), ReleaseError> {
    if body == [0, 0, 0, 0, 0, 0, 1, 0, 0] {
        Ok(())
    } else {
        Err(Error::TpmMalformedResponse.into())
    }
}
impl<S: SubmitCommand> Operation<'_, '_, S> {
    fn command<T>(
        &mut self,
        command: &[u8],
        tag: u16,
        parse: impl FnOnce(&[u8]) -> Result<T, ReleaseError>,
    ) -> Result<T, ReleaseError> {
        self.last_command = u32::from_be_bytes(command[6..10].try_into().unwrap());
        submit(&mut self.fence.reader, command, tag, parse)
    }

    fn handle(&self) -> u32 {
        match &self.phase {
            Phase::Live(s) | Phase::Flushing(s) => s.0,
            _ => unreachable!("phase-owned policy session"),
        }
    }

    fn run(
        &mut self,
        enrollment: &VerifiedEnrollment,
        snapshot: &InstalledSnapshot,
    ) -> Result<(), ReleaseError> {
        let mut public = [0; 14];
        header(&mut public, NO_SESSIONS, 0x173);
        public[10..].copy_from_slice(&PERSISTENT_OBJECT.to_be_bytes());
        self.command(&public, NO_SESSIONS, |body| {
            let mut fields = Fields(body);
            let public = fields.blob()?;
            let name = fields.blob()?;
            let qualified = fields.blob()?;
            if !fields.0.is_empty()
                || name != enrollment.name
                || name[2..] != sha256::digest(public)
                || qualified.len() != 34
                || qualified[..2] != SHA256.to_be_bytes()
            {
                return Err(ReleaseError::Object);
            }
            let mut fields = Fields(public);
            if fields.u16()? != 8
                || fields.u16()? != SHA256
                || fields.u32()? != 0x12
                || fields.blob()? != enrollment.policy
                || fields.u16()? != 0x10
                || fields.blob()?.len() != 32
                || !fields.0.is_empty()
            {
                return Err(ReleaseError::Object);
            }
            Ok(())
        })?;
        let mut random = [0; 12];
        header(&mut random, NO_SESSIONS, 0x17b);
        random[10..].copy_from_slice(&32u16.to_be_bytes());
        let nonce = self.command(&random, NO_SESSIONS, |body| {
            let mut fields = Fields(body);
            let mut nonce = Zeroizing::new([0; 32]);
            let bytes: &[u8; 32] =
                fields.blob()?.try_into().map_err(|_| Error::TpmMalformedResponse)?;
            nonce.copy_from_slice(bytes);
            if !fields.0.is_empty() {
                return Err(Error::TpmMalformedResponse.into());
            }
            Ok(nonce)
        })?;
        let mut start = Zeroizing::new([0; 59]);
        header(&mut *start, NO_SESSIONS, 0x176);
        start[10..14].copy_from_slice(&0x40000007u32.to_be_bytes());
        start[14..18].copy_from_slice(&0x40000007u32.to_be_bytes());
        start[18..20].copy_from_slice(&32u16.to_be_bytes());
        start[20..52].copy_from_slice(&*nonce);
        start[54] = 1;
        start[55..57].copy_from_slice(&0x10u16.to_be_bytes());
        start[57..].copy_from_slice(&SHA256.to_be_bytes());
        self.phase = Phase::StartSubmitted;
        let session = self.command(&*start, NO_SESSIONS, |body| {
            let mut fields = Fields(body);
            let handle = fields.u32()?;
            if !(0x03000000..=0x03ffffff).contains(&handle)
                || fields.blob()?.len() != 32
                || !fields.0.is_empty()
            {
                return Err(Error::TpmMalformedResponse.into());
            }
            Ok(PolicySession(handle))
        })?;
        self.phase = Phase::Live(session);
        let mut pcr = [0; 58];
        header(&mut pcr, NO_SESSIONS, 0x17f);
        pcr[10..14].copy_from_slice(&self.handle().to_be_bytes());
        pcr[14..16].copy_from_slice(&32u16.to_be_bytes());
        pcr[16..48].copy_from_slice(&sha256::digest(&enrollment.pcrs));
        pcr[48..52].copy_from_slice(&1u32.to_be_bytes());
        pcr[52..54].copy_from_slice(&SHA256.to_be_bytes());
        pcr[54..].copy_from_slice(&[3, 0x90, 0, 0]);
        self.command(&pcr, NO_SESSIONS, empty)?;
        self.policy_nv(self.fence.reader.indices[0], 0, &enrollment.counter.to_be_bytes())?;
        let index = self.fence.reader.indices[snapshot.slot + 1];
        for (number, part) in snapshot.record.as_chunks::<32>().0.iter().enumerate() {
            self.policy_nv(index, (8 + 32 * number) as u16, part)?;
        }
        let mut code = [0; 18];
        header(&mut code, NO_SESSIONS, 0x16c);
        code[10..14].copy_from_slice(&self.handle().to_be_bytes());
        code[14..].copy_from_slice(&0x15eu32.to_be_bytes());
        self.command(&code, NO_SESSIONS, empty)?;
        let mut unseal = [0; 27];
        header(&mut unseal, SESSIONS, 0x15e);
        unseal[10..14].copy_from_slice(&PERSISTENT_OBJECT.to_be_bytes());
        unseal[14..18].copy_from_slice(&9u32.to_be_bytes());
        unseal[18..22].copy_from_slice(&self.handle().to_be_bytes());
        unseal[24] = 1;
        let key = self.command(&unseal, SESSIONS, |body| {
            let mut fields = Fields(body);
            let size = fields.u32()? as usize;
            let mut params = Fields(fields.take(size)?);
            let secret = params.blob()?;
            if secret.len() != 32
                || !params.0.is_empty()
                || fields.blob()?.len() != 32
                || fields.take(1)? != [1]
                || !fields.blob()?.is_empty()
                || !fields.0.is_empty()
            {
                return Err(Error::TpmMalformedResponse.into());
            }
            let mut key = Zeroizing::new([0; 32]);
            key.copy_from_slice(secret);
            Ok(key)
        })?;
        self.key = key;
        let old = core::mem::replace(&mut self.phase, Phase::Complete);
        let Phase::Live(session) = old else {
            unreachable!()
        };
        self.phase = Phase::Flushing(session);
        let mut flush = [0; 14];
        header(&mut flush, NO_SESSIONS, 0x165);
        flush[10..].copy_from_slice(&self.handle().to_be_bytes());
        self.command(&flush, NO_SESSIONS, empty)?;
        self.phase = Phase::Complete;
        Ok(())
    }

    fn policy_nv(&mut self, index: u32, offset: u16, operand: &[u8]) -> Result<(), ReleaseError> {
        if operand.is_empty() || operand.len() > 32 {
            return Err(ReleaseError::Enrollment);
        }
        let mut command = Zeroizing::new([0; MAX_COMMAND]);
        let length = 73 + operand.len();
        header(&mut command[..length], SESSIONS, 0x149);
        command[10..14].copy_from_slice(&index.to_be_bytes());
        command[14..18].copy_from_slice(&index.to_be_bytes());
        command[18..22].copy_from_slice(&self.handle().to_be_bytes());
        command[22..26].copy_from_slice(&41u32.to_be_bytes());
        command[26..30].copy_from_slice(&PASSWORD_SESSION.to_be_bytes());
        command[33..35].copy_from_slice(&32u16.to_be_bytes());
        command[35..67].copy_from_slice(self.fence.reader.authorization);
        command[67..69].copy_from_slice(&(operand.len() as u16).to_be_bytes());
        command[69..69 + operand.len()].copy_from_slice(operand);
        command[69 + operand.len()..71 + operand.len()].copy_from_slice(&offset.to_be_bytes());
        self.command(&command[..length], SESSIONS, password_empty)
    }
}

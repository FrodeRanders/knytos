//! Public native fixture boundary. The enrolled guard supplies these modules
//! from its captured RAM disk after resolving TPM state. This adapter does not
//! authenticate arbitrary Limine modules or provide verifier rollback/custody.
use knytos_launch::trust::{
    self,
    installation::{
        self,
        CommitOutcome,
        OpenMode,
        ProtectedStore,
        Record,
        Session,
        handoff,
    },
    signed_policy::BootstrapKey,
};
use zeroize::Zeroizing;

use super::PreparedBootTrust;
pub(super) mod tpm;

pub(crate) const CLUSTER: &[u8] = b"installation-tests";
const BOOTSTRAP: [u8; 32] = [
    67, 4, 107, 254, 64, 146, 179, 233, 73, 148, 234, 218, 21, 220, 194, 13, 138, 170, 7, 182, 88,
    253, 57, 84, 235, 142, 14, 251, 139, 220, 165, 222,
];

// Documented ABI boundary: the authenticated parent transfers one immutable
// public snapshot after the kernel independently reads the locked TPM state.
// The retained native transport supplies no production TPM identity or custody.
struct CapturedRecord(Record);
impl ProtectedStore for CapturedRecord {
    fn read_resolved(&mut self) -> Result<Option<Record>, installation::Error> {
        Ok(Some(self.0))
    }

    fn compare_exchange(&mut self, _: Option<&Record>, _: &Record) -> CommitOutcome {
        CommitOutcome::Rejected
    }
}
pub(crate) fn prepare() -> PreparedBootTrust {
    use crate::environment::boot_protocol::limine::{
        BOOT_EXECUTABLE_REQUEST,
        BOOT_POLICY_MODULES_REQUEST,
    };
    let response =
        BOOT_POLICY_MODULES_REQUEST.response().expect("[boot handoff fixture] missing modules");
    let files = response.modules();
    assert!(files.len() <= handoff::MAX_MODULES, "[boot handoff fixture] module count rejected");
    // Inherited Limine files stay boot-owned and outside MEMMAP_USABLE. Never
    // adopt them as runtime capabilities or infer physical cleanup authority.
    let modules = handoff::Modules::parse(files.iter().map(|file| (file.cmdline(), file.data())))
        .unwrap_or_else(|error| panic!("[boot handoff fixture] modules rejected: {error:?}"));
    let executable = BOOT_EXECUTABLE_REQUEST
        .response()
        .expect("[boot handoff fixture] missing executable")
        .executable_file();
    let artifacts = modules
        .artifacts(executable.data())
        .unwrap_or_else(|error| panic!("[boot handoff fixture] executable rejected: {error:?}"));
    let hardware = tpm::capture();
    assert!(
        modules.record == hardware.record(),
        "[boot handoff fixture] TPM installation mismatch"
    );
    let mut store = CapturedRecord(*hardware.record());
    let bootstrap = BootstrapKey::new(BOOTSTRAP).unwrap();
    let mut session = Session::open(
        &mut store,
        &bootstrap,
        trust::cluster_id(CLUSTER).unwrap(),
        OpenMode::Installed,
    )
    .unwrap_or_else(|error| panic!("[boot handoff fixture] installed state rejected: {error:?}"));
    let selected = session
        .select(&artifacts)
        .unwrap_or_else(|error| panic!("[boot handoff fixture] selection rejected: {error:?}"));
    let revision = u64::from_le_bytes(modules.record[8..16].try_into().unwrap());
    let sequence = selected.policy().policy().public().sequence;
    let mut prepared =
        PreparedBootTrust::verified(*selected.policy(), CLUSTER, Zeroizing::new([77; 32]))
            .unwrap_or_else(|_| panic!("[boot handoff fixture] recipient mismatch"));
    prepared.installation_digest = Some(selected.installation_digest());
    prepared.tpm = Some(hardware);
    // Authenticate/decrypt once, outside boot-slot locks and before artifact
    // authority selection. The resulting erasing owner moves into composition.
    prepared.handoff_management = artifacts
        .management
        .map(|bytes| prepared.management_profile(bytes))
        .transpose()
        .unwrap_or_else(|error| panic!("[boot handoff fixture] management rejected: {error:?}"));
    crate::logln!(
        "[boot handoff fixture] selected installed revision={revision} policy={sequence} \
         management={}",
        prepared.handoff_management.is_some()
    );
    prepared
}

/// Native failure-path control using the real, already-open profile owner.
/// A held profile must reject before policy locking/publication, then remain
/// available for the one legitimate transfer. This is not a second decryption.
pub(crate) fn check_retained_profile(
    prepared: PreparedBootTrust,
    name_service: crate::service::supervisor::NameServiceHandle,
) -> PreparedBootTrust {
    let Some(profile) = prepared.handoff_management.as_ref() else {
        return prepared;
    };
    let identity = (profile.bytes().as_ptr(), profile.bytes().len());
    let installation = prepared.installation_digest;
    let tpm_record = *prepared.tpm.as_ref().expect("retained TPM owner").record();
    let returned = match prepared.publish(name_service) {
        Err(returned) => returned,
        Ok(_) => panic!("[boot handoff fixture] held profile reached publication"),
    };
    let profile = returned.handoff_management.as_ref().expect("retained management owner");
    assert_eq!((profile.bytes().as_ptr(), profile.bytes().len()), identity);
    assert_eq!(returned.installation_digest, installation);
    assert_eq!(returned.tpm.as_ref().expect("returned TPM owner").record(), &tpm_record);
    assert!(super::configured_admission_trust().is_none());
    crate::logln!("[boot handoff fixture] profile publication rejection retained owner");
    returned
}

//! Public development fixture selection, generated from final immutable files.
use std::{
    fs,
    path::Path,
};

use ed25519_compact::{
    KeyPair,
    Seed,
};
use knytos_launch::{
    operations,
    trust::{
        self,
        AdmissionTrust,
        ProductionTrustCandidate,
        installation::{
            BootArtifacts,
            CommitOutcome,
            Error,
            OpenMode,
            ProtectedStore,
            Record,
            Session,
            nv::SLOT_LEN,
        },
        signed_policy::{
            self,
            BootstrapKey,
        },
    },
};
use zeroize::Zeroizing;
#[path = "support/recipient.rs"]
mod recipient;
fn pair(seed: u8) -> KeyPair {
    KeyPair::from_seed(Seed::new([seed; 32]))
}
struct Capture(Option<Record>);
impl ProtectedStore for Capture {
    fn read_resolved(&mut self) -> Result<Option<Record>, Error> {
        Ok(self.0)
    }

    fn compare_exchange(
        &mut self,
        expected: Option<&Record>,
        replacement: &Record,
    ) -> CommitOutcome {
        if self.0.as_ref() != expected {
            return CommitOutcome::Conflict;
        }
        self.0 = Some(*replacement);
        CommitOutcome::Confirmed
    }
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args_os().collect();
    if args.len() != 6 && args.len() != 7 {
        return Err("expected output-directory loader configuration kernel management-or-dash \
                    [recipient-key-file]"
            .into());
    }
    // Explicit custody qualification may supply fresh private material. The
    // separate native public-key fixture continues to use its known test key.
    let recipient = if args.len() == 7 {
        recipient::read(Path::new(&args[6]))?
    } else {
        Zeroizing::new([77; 32])
    };
    let directory = Path::new(&args[1]);
    fs::create_dir(directory)?;
    let loader = fs::read(&args[2])?;
    let configuration = fs::read(&args[3])?;
    let kernel = fs::read(&args[4])?;
    let management = if args[5] == "-" {
        None
    } else {
        Some(fs::read(&args[5])?)
    };
    let cluster = trust::cluster_id(b"installation-tests").unwrap();
    let public = AdmissionTrust {
        sequence: 7,
        cluster_id: cluster,
        artifact_key: *pair(20).pk,
        deployment_key: *pair(21).pk,
        operations_key: *pair(22).pk,
        recipient_key: operations::recipient_public_key(&recipient).unwrap(),
    };
    let candidate = ProductionTrustCandidate::validate(public, &cluster, 1).unwrap();
    let bootstrap = BootstrapKey::new(*pair(31).pk).unwrap();
    let mut policy = signed_policy::encode_unsigned(&candidate, &bootstrap, [0; 32]).unwrap();
    let signature = pair(31).sk.sign(signed_policy::signature_digest(&policy).unwrap(), None);
    signed_policy::set_signature(&mut policy, signature.as_ref().try_into().unwrap()).unwrap();
    let mut store = Capture(None);
    let mut session = Session::open(
        &mut store,
        &bootstrap,
        cluster,
        OpenMode::Enrollment {
            minimum_policy_sequence: 7,
        },
    )
    .unwrap();
    let artifacts = BootArtifacts {
        loader: &loader,
        configuration: &configuration,
        kernel: &kernel,
        management: management.as_deref(),
    };
    let prepared = session.prepare(&policy, &artifacts).unwrap();
    session.commit(prepared).unwrap();
    let record = store.0.unwrap();
    fs::write(directory.join("installation.bin"), record)?;
    fs::write(directory.join("policy.bin"), policy)?;
    // The disposable swtpm fixture's first initialized counter is 1. Its first
    // committed selection uses counter 2. Real adapters must read the actual value.
    let mut slot = [0; SLOT_LEN];
    slot[..8].copy_from_slice(&2u64.to_be_bytes());
    slot[8..520].copy_from_slice(&record);
    let digest = knytos_launch::sha256::digest(&slot[..520]);
    slot[520..].copy_from_slice(&digest);
    fs::write(directory.join("slot0.bin"), slot)?;
    fs::write(directory.join("slot1.bin"), [0; SLOT_LEN])?;
    Ok(())
}

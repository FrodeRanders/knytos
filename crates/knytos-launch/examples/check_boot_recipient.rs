//! Host-only recipient release check; private inputs belong to the test owner.
use std::{
    fs,
    path::Path,
};

use ed25519_compact::{
    KeyPair,
    Seed,
};
use knytos_launch::{
    management::sealed,
    operations,
    trust::{
        self,
        installation::{
            self,
            BootArtifacts,
            CommitOutcome,
            OpenMode,
            ProtectedStore,
            Record,
            Session,
        },
        signed_policy::BootstrapKey,
    },
};
#[path = "support/recipient.rs"]
mod recipient;

struct Captured(Record);
impl ProtectedStore for Captured {
    fn read_resolved(&mut self) -> Result<Option<Record>, installation::Error> {
        Ok(Some(self.0))
    }

    fn compare_exchange(&mut self, _: Option<&Record>, _: &Record) -> CommitOutcome {
        CommitOutcome::Rejected
    }
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args_os().collect();
    if args.len() != 3 {
        return Err("expected fixture-directory released-recipient-key-file".into());
    }
    let input = Path::new(&args[1]);
    let key = recipient::read(Path::new(&args[2]))?;
    let record: Record = fs::read(input.join("selection/installation.bin"))?
        .try_into()
        .map_err(|_| "record length")?;
    // The host fixture captures this exact record during authorized enrollment;
    // ordinary files do not become protected production state through this API.
    let mut store = Captured(record);
    let bootstrap = BootstrapKey::new(*KeyPair::from_seed(Seed::new([31; 32])).pk).unwrap();
    let mut session = Session::open(
        &mut store,
        &bootstrap,
        trust::cluster_id(b"installation-tests").unwrap(),
        OpenMode::Installed,
    )
    .map_err(|e| format!("state: {e:?}"))?;
    let loader = fs::read(input.join("loader"))?;
    let configuration = fs::read(input.join("configuration"))?;
    let kernel = fs::read(input.join("kernel"))?;
    let management = fs::read(input.join("resources/good.bin"))?;
    let artifacts = BootArtifacts {
        loader: &loader,
        configuration: &configuration,
        kernel: &kernel,
        management: Some(&management),
    };
    let selected = session.select(&artifacts).map_err(|e| format!("selection: {e:?}"))?;
    let public = selected.policy().policy().public();
    if operations::recipient_public_key(&key).map_err(|e| format!("recipient: {e:?}"))?
        != public.recipient_key
    {
        return Err("released key does not match installed recipient".into());
    }
    let _profile =
        sealed::open(&management, public, &key).map_err(|e| format!("management: {e:?}"))?;
    println!("TPM recipient authenticated installed management resource");
    Ok(())
}

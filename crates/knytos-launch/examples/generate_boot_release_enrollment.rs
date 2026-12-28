//! Disposable independently signed release enrollment; no private recipient input.
use std::fs;

use ed25519_compact::{
    KeyPair,
    Seed,
};
use knytos_launch::trust::installation::{
    Record,
    tpm2::recipient,
};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args_os().collect();
    if args.len() != 7 {
        return Err("expected record counter PCR-file policy-file name-file output".into());
    }
    let record: Record = fs::read(&args[1])?.try_into().map_err(|_| "record length")?;
    let counter = args[2].to_str().ok_or("counter")?.parse()?;
    let pcrs = fs::read(&args[3])?.try_into().map_err(|_| "PCR length")?;
    let policy = fs::read(&args[4])?.try_into().map_err(|_| "policy length")?;
    let name = fs::read(&args[5])?.try_into().map_err(|_| "name length")?;
    let mut bytes = recipient::encode_unsigned(&record, counter, &pcrs, &policy, &name)
        .map_err(|e| format!("enrollment: {e:?}"))?;
    let key = KeyPair::from_seed(Seed::new([31; 32]));
    let signature = key.sk.sign(recipient::signature_digest(&bytes).unwrap(), None);
    bytes[192..].copy_from_slice(signature.as_ref());
    fs::write(&args[6], bytes)?;
    Ok(())
}

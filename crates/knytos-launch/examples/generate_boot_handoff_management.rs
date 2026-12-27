//! Disposable P-384 management credentials sealed to the public handoff policy.
use std::{
    fs,
    path::Path,
};

use ed25519_compact::{
    KeyPair,
    Seed,
};
use knytos_launch::{
    management::{
        self,
        Enrollment,
        Limits,
        ProfileInput,
        Role,
        sealed,
    },
    operations,
    sha256,
    trust::{
        self,
        AdmissionTrust,
    },
};
use rand_core::UnwrapErr;
use zeroize::Zeroizing;
#[path = "support/recipient.rs"]
mod recipient;
fn pair(seed: u8) -> KeyPair {
    KeyPair::from_seed(Seed::new([seed; 32]))
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args_os().collect();
    if args.len() != 3 && args.len() != 4 {
        return Err("expected credentials-directory output-directory [recipient-key-file]".into());
    }
    let recipient = if args.len() == 4 {
        recipient::read(Path::new(&args[3]))?
    } else {
        Zeroizing::new([77; 32])
    };
    let input = Path::new(&args[1]);
    let output = Path::new(&args[2]);
    fs::create_dir(output)?;
    let server = fs::read(input.join("server.der"))?;
    let root = fs::read(input.join("ca.der"))?;
    let key = Zeroizing::new(fs::read(input.join("server-key.der"))?);
    let reader = fs::read(input.join("reader.der"))?;
    let admin = fs::read(input.join("administrator.der"))?;
    let profile = ProfileInput {
        limits: Limits::DEFAULT,
        server_chain: &[&server],
        server_key: &key,
        client_roots: &[&root],
        operators: &[
            Enrollment {
                certificate_sha256: sha256::digest(&reader),
                role: Role::Reader,
            },
            Enrollment {
                certificate_sha256: sha256::digest(&admin),
                role: Role::Administrator,
            },
        ],
    };
    let mut bytes = Zeroizing::new(vec![0; management::encoded_len(&profile).unwrap()]);
    management::encode(&profile, &mut bytes).unwrap();
    let mut public = AdmissionTrust {
        sequence: 7,
        cluster_id: trust::cluster_id(b"installation-tests").unwrap(),
        artifact_key: *pair(20).pk,
        deployment_key: *pair(21).pk,
        operations_key: *pair(22).pk,
        recipient_key: operations::recipient_public_key(&recipient).unwrap(),
    };
    for (name, sequence) in [("good.bin", 7), ("wrong-policy.bin", 8)] {
        public.sequence = sequence;
        let mut resource = vec![0; sealed::HEADER_LEN + bytes.len()];
        sealed::seal_unsigned(&bytes, &public, &mut UnwrapErr(getrandom::SysRng), &mut resource)
            .unwrap();
        let signature = pair(22).sk.sign(sealed::signature_digest(&resource).unwrap(), None);
        sealed::set_signature(&mut resource, signature.as_ref().try_into().unwrap()).unwrap();
        fs::write(output.join(name), &resource)?;
        if sequence == 7 {
            resource[112] ^= 1;
            fs::write(output.join("signature.bin"), resource)?;
        }
    }
    Ok(())
}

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
        installation::BootArtifacts,
        signed_policy::{
            self,
            BootstrapKey,
        },
    },
};

// Public deterministic host fixtures. This backend supplies no hardware assurance.
pub fn pair(seed: u8) -> KeyPair {
    KeyPair::from_seed(Seed::new([seed; 32]))
}
pub fn anchor() -> BootstrapKey {
    BootstrapKey::new(*pair(31).pk).unwrap()
}
pub fn cluster() -> [u8; 32] {
    trust::cluster_id(b"installation-tests").unwrap()
}
pub fn policy(sequence: u64, predecessor: [u8; 32]) -> [u8; signed_policy::ENCODED_LEN] {
    let candidate = ProductionTrustCandidate::validate(
        AdmissionTrust {
            sequence,
            cluster_id: cluster(),
            artifact_key: *pair(20).pk,
            deployment_key: *pair(21).pk,
            operations_key: *pair(22).pk,
            recipient_key: operations::recipient_public_key(&[77; 32]).unwrap(),
        },
        &cluster(),
        1,
    )
    .unwrap();
    let mut bytes = signed_policy::encode_unsigned(&candidate, &anchor(), predecessor).unwrap();
    let sig = pair(31).sk.sign(signed_policy::signature_digest(&bytes).unwrap(), None);
    signed_policy::set_signature(&mut bytes, sig.as_ref().try_into().unwrap()).unwrap();
    bytes
}
pub fn artifacts(management: Option<&[u8]>) -> BootArtifacts<'_> {
    BootArtifacts {
        loader: b"signed EFI",
        configuration: b"enrolled config",
        kernel: b"kernel",
        management,
    }
}

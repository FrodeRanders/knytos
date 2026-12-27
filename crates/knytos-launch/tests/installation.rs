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
        installation::*,
        signed_policy::{
            self,
            BootstrapKey,
        },
    },
};

// Public deterministic host fixtures. This backend supplies no hardware assurance.
fn pair(seed: u8) -> KeyPair {
    KeyPair::from_seed(Seed::new([seed; 32]))
}
fn anchor() -> BootstrapKey {
    BootstrapKey::new(*pair(31).pk).unwrap()
}
fn cluster() -> [u8; 32] {
    trust::cluster_id(b"installation-tests").unwrap()
}
fn policy(sequence: u64, predecessor: [u8; 32]) -> [u8; signed_policy::ENCODED_LEN] {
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
fn artifacts(management: Option<&[u8]>) -> BootArtifacts<'_> {
    BootArtifacts {
        loader: b"signed EFI",
        configuration: b"enrolled config",
        kernel: b"kernel",
        management,
    }
}
#[derive(Default)]
struct Store {
    record: Option<Record>,
    writes: usize,
    reads: usize,
    failure: Option<CommitOutcome>,
    persist_uncertain: bool,
    read_error: bool,
}
impl ProtectedStore for Store {
    fn read_resolved(&mut self) -> Result<Option<Record>, Error> {
        self.reads += 1;
        if self.read_error {
            Err(Error::Storage)
        } else {
            Ok(self.record)
        }
    }

    fn compare_exchange(
        &mut self,
        expected: Option<&Record>,
        replacement: &Record,
    ) -> CommitOutcome {
        self.writes += 1;
        if self.record.as_ref() != expected {
            return CommitOutcome::Conflict;
        }
        if let Some(result) = self.failure {
            if result == CommitOutcome::Uncertain && self.persist_uncertain {
                self.record = Some(*replacement);
            }
            return result;
        }
        self.record = Some(*replacement);
        CommitOutcome::Confirmed
    }
}
fn enroll(store: &mut Store) -> Record {
    let key = anchor();
    let mut s = Session::open(
        store,
        &key,
        cluster(),
        OpenMode::Enrollment {
            minimum_policy_sequence: 7,
        },
    )
    .unwrap();
    let p = s.prepare(&policy(7, [0; 32]), &artifacts(Some(b"credentials A"))).unwrap();
    s.commit(p).unwrap();
    store.record.unwrap()
}
#[test]
fn enrollment_preparation_cannot_select_or_write_and_drop_is_inert() {
    let key = anchor();
    let mut store = Store::default();
    {
        let mut s = Session::open(
            &mut store,
            &key,
            cluster(),
            OpenMode::Enrollment {
                minimum_policy_sequence: 7,
            },
        )
        .unwrap();
        let prepared = s.prepare(&policy(7, [0; 32]), &artifacts(None)).unwrap();
        assert!(matches!(s.select(&artifacts(None)), Err(Error::MissingInstallation)));
        drop(prepared);
    }
    assert_eq!(store.writes, 0);
    assert!(store.record.is_none());
}
#[test]
fn exact_selection_binds_every_artifact_and_management_presence() {
    let mut store = Store::default();
    let record = enroll(&mut store);
    let key = anchor();
    assert_eq!(&record[..8], b"CBINST01");
    assert_eq!(record.len(), 512);
    let mut s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
    {
        let input = artifacts(Some(b"credentials A"));
        let selected = s.select(&input).unwrap();
        assert_eq!(selected.installation_digest(), record_digest(&record));
        assert_eq!(selected.policy().policy().public().sequence, 7);
    }
    for component in 0..5 {
        let mut changed = artifacts(Some(b"credentials A"));
        match component {
            0 => changed.loader = b"old signed EFI",
            1 => changed.configuration = b"other config",
            2 => changed.kernel = b"old signed kernel",
            3 => changed.management = Some(b"credentials B"),
            _ => changed.management = None,
        }
        assert!(matches!(s.select(&changed), Err(Error::ArtifactMismatch)));
    }
}
#[test]
fn management_replacement_under_same_policy_needs_an_installation_commit() {
    let key = anchor();
    let mut store = Store::default();
    let previous = enroll(&mut store);
    let mut s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
    let next = s.prepare(&policy(7, [0; 32]), &artifacts(Some(b"credentials B"))).unwrap();
    assert!(matches!(s.select(&artifacts(Some(b"credentials B"))), Err(Error::ArtifactMismatch)));
    s.commit(next).unwrap();
    assert!(matches!(s.select(&artifacts(Some(b"credentials A"))), Err(Error::ArtifactMismatch)));
    assert!(s.select(&artifacts(Some(b"credentials B"))).is_ok());
    let current = store.record.unwrap();
    assert_eq!(&current[16..48], &record_digest(&previous));
    assert_eq!(u64::from_le_bytes(current[8..16].try_into().unwrap()), 2);
}
#[test]
fn stale_preparation_rejects_without_a_second_write() {
    let key = anchor();
    let mut store = Store::default();
    enroll(&mut store);
    let mut s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
    let first = s.prepare(&policy(7, [0; 32]), &artifacts(Some(b"first"))).unwrap();
    let stale = s.prepare(&policy(7, [0; 32]), &artifacts(Some(b"stale"))).unwrap();
    s.commit(first).unwrap();
    assert_eq!(s.commit(stale), Err(Error::Conflict));
    assert!(s.select(&artifacts(Some(b"first"))).is_ok());
    assert_eq!(store.writes, 2);
}
#[test]
fn unconfirmed_commit_blocks_selection_and_replay_until_resolved_reopen() {
    for outcome in [CommitOutcome::Conflict, CommitOutcome::Uncertain] {
        for persisted in [false, true] {
            let key = anchor();
            let mut store = Store::default();
            let old = enroll(&mut store);
            store.failure = Some(outcome);
            store.persist_uncertain = persisted;
            let mut s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
            let next = s.prepare(&policy(7, [0; 32]), &artifacts(Some(b"replacement"))).unwrap();
            assert_eq!(
                s.commit(next),
                Err(if outcome == CommitOutcome::Conflict {
                    Error::Conflict
                } else {
                    Error::CommitUncertain
                })
            );
            assert!(matches!(
                s.prepare(&policy(7, [0; 32]), &artifacts(None)),
                Err(Error::Blocked)
            ));
            assert!(matches!(s.select(&artifacts(Some(b"credentials A"))), Err(Error::Blocked)));
            let expected = if outcome == CommitOutcome::Uncertain && persisted {
                b"replacement".as_slice()
            } else {
                b"credentials A".as_slice()
            };
            store.failure = None;
            let mut reopened =
                Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
            assert!(reopened.select(&artifacts(Some(expected))).is_ok());
            assert_eq!(store.writes, 2);
            assert_eq!(store.record == Some(old), expected == b"credentials A");
        }
    }
}
#[test]
fn definite_rejection_preserves_the_installed_boot() {
    let key = anchor();
    let mut store = Store::default();
    let old = enroll(&mut store);
    store.failure = Some(CommitOutcome::Rejected);
    let mut s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
    let next = s.prepare(&policy(7, [0; 32]), &artifacts(None)).unwrap();
    assert_eq!(s.commit(next), Err(Error::CommitRejected));
    assert!(s.select(&artifacts(Some(b"credentials A"))).is_ok());
    assert_eq!(store.record, Some(old));
}
#[test]
fn corrupt_missing_foreign_or_unreadable_state_never_enrolls_implicitly() {
    let key = anchor();
    let mut store = Store::default();
    assert!(matches!(
        Session::open(&mut store, &key, cluster(), OpenMode::Installed),
        Err(Error::MissingInstallation)
    ));
    let original = enroll(&mut store);
    assert!(matches!(
        Session::open(
            &mut store,
            &key,
            cluster(),
            OpenMode::Enrollment {
                minimum_policy_sequence: 7
            }
        ),
        Err(Error::AlreadyEnrolled)
    ));
    for offset in [0, 8, 16, 48, 120, 375, 472, 473] {
        let mut bad = original;
        bad[offset] ^= 0xff;
        store.record = Some(bad);
        assert!(
            Session::open(&mut store, &key, cluster(), OpenMode::Installed).is_err(),
            "offset {offset}"
        );
    }
    store.record = Some(original);
    store.read_error = true;
    assert!(matches!(
        Session::open(&mut store, &key, cluster(), OpenMode::Installed),
        Err(Error::Storage)
    ));
    store.read_error = false;
    assert!(Session::open(&mut store, &key, [1; 32], OpenMode::Installed).is_err());
    assert!(
        Session::open(
            &mut store,
            &BootstrapKey::new(*pair(32).pk).unwrap(),
            cluster(),
            OpenMode::Installed
        )
        .is_err()
    );
    assert_eq!(store.writes, 1);
}
#[test]
fn policy_rotation_uses_lineage_and_blocks_old_authority() {
    let key = anchor();
    let mut store = Store::default();
    enroll(&mut store);
    let original = policy(7, [0; 32]);
    let digest = signed_policy::signature_digest(&original).unwrap();
    let mut s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
    assert!(s.prepare(&policy(9, digest), &artifacts(None)).is_err());
    assert!(s.prepare(&policy(8, [0; 32]), &artifacts(None)).is_err());
    let next = s.prepare(&policy(8, digest), &artifacts(None)).unwrap();
    s.commit(next).unwrap();
    assert!(s.prepare(&original, &artifacts(None)).is_err());
    assert_eq!(s.select(&artifacts(None)).unwrap().policy().policy().public().sequence, 8);
}
#[test]
fn empty_artifacts_and_revision_wrap_reject_without_writes() {
    let key = anchor();
    let mut store = Store::default();
    enroll(&mut store);
    {
        let s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
        for index in 0..4 {
            let mut input = artifacts(None);
            match index {
                0 => input.loader = b"",
                1 => input.configuration = b"",
                2 => input.kernel = b"",
                _ => input.management = Some(b""),
            }
            assert!(matches!(s.prepare(&policy(7, [0; 32]), &input), Err(Error::EmptyArtifact)));
        }
    }
    let mut record = store.record.unwrap();
    record[8..16].copy_from_slice(&u64::MAX.to_le_bytes());
    record[16] = 1;
    store.record = Some(record);
    let s = Session::open(&mut store, &key, cluster(), OpenMode::Installed).unwrap();
    assert!(matches!(
        s.prepare(&policy(7, [0; 32]), &artifacts(None)),
        Err(Error::RevisionExhausted)
    ));
}
#[test]
fn preparation_cannot_cross_enrollment_anchors_clusters_or_floors() {
    let key = anchor();
    let other = BootstrapKey::new(*pair(32).pk).unwrap();
    for (receiver_key, receiver_cluster, floor) in
        [(other, cluster(), 7), (key, [1; 32], 7), (key, cluster(), 8)]
    {
        let mut store = Store::default();
        let s = Session::open(
            &mut store,
            &key,
            cluster(),
            OpenMode::Enrollment {
                minimum_policy_sequence: 7,
            },
        )
        .unwrap();
        let prepared = s.prepare(&policy(7, [0; 32]), &artifacts(None)).unwrap();
        let mut receiver = Session::open(
            &mut store,
            &receiver_key,
            receiver_cluster,
            OpenMode::Enrollment {
                minimum_policy_sequence: floor,
            },
        )
        .unwrap();
        assert!(receiver.commit(prepared).is_err());
        assert_eq!(store.writes, 0);
    }
}

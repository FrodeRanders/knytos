// Public GCM known-answer/tamper control shared by host tests and the signed
// opt-in EL0 security probe. This is not included in ordinary service code.
pub(crate) fn check() {
    type Cipher = <embedded_tls::Aes256GcmSha384 as embedded_tls::TlsCipherSuite>::Cipher;
    let cipher = Cipher::new(&[0u8; 32]);
    let nonce = [0u8; 12];
    let mut block = [0u8; 16];
    let expected = [
        0xce, 0xa7, 0x40, 0x3d, 0x4d, 0x60, 0x6b, 0x6e, 0x07, 0x4e, 0xc5, 0xd3, 0xba, 0xf3, 0x9d,
        0x18,
    ];
    let tag = cipher.encrypt(&nonce, b"", &mut block).unwrap();
    assert_eq!(block, expected);
    assert_eq!(
        tag,
        [
            0xd0, 0xd1, 0xc8, 0xa7, 0x99, 0x99, 0x6b, 0xf0, 0x26, 0x5b, 0x98, 0xb5, 0xd4, 0x8a,
            0xb9, 0x19
        ]
    );
    let mut invalid = tag;
    invalid[0] ^= 1;
    assert!(cipher.decrypt(&nonce, b"", &mut block, &invalid).is_err());
    assert_eq!(block, expected);
    cipher.decrypt(&nonce, b"", &mut block, &tag).unwrap();
    assert_eq!(block, [0; 16]);
}

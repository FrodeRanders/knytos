//! Registered TLS backend and typed mTLS key preparation.

use aes_gcm::{
    AeadInPlace,
    KeyInit,
};
use embassy_crypto::{
    Error,
    driver::InOutBuf,
};
use embassy_crypto_rustcrypto as _;

/// Preserve Knytos' P-384 SEC1 validation before constructing an Embassy key.
pub(super) fn load_client_key(
    der: &[u8],
) -> Result<embedded_tls::PrivateKey, embedded_tls::TlsError> {
    let typed = p384::SecretKey::from_sec1_der(der)
        .map_err(|_| embedded_tls::TlsError::InvalidPrivateKey)?;
    let scalar = zeroize::Zeroizing::new(typed.to_bytes());
    embassy_crypto::p384::SigningKey::from_bytes((&*scalar).into())
        .map(embedded_tls::PrivateKey::EcdsaP384)
        .map_err(|_| embedded_tls::TlsError::InvalidPrivateKey)
}

// One explicit backend owns the cipher; Embassy's opaque Drop forwards here.
struct ErasingGcm;
impl embassy_crypto::driver::Aes256Gcm for ErasingGcm {
    type Context = aes_gcm::Aes256Gcm;

    fn init(key: &[u8; 32]) -> Self::Context {
        Self::Context::new(key.into())
    }

    fn encrypt(
        ctx: &Self::Context,
        nonce: &[u8; 12],
        aad: &[u8],
        buffer: InOutBuf<'_, '_, u8>,
        tag: &mut [u8; 16],
    ) -> Result<(), Error> {
        let result = ctx
            .encrypt_in_place_detached(nonce.into(), aad, buffer.into_out_with_copied_in())
            .map_err(|_| Error::InvalidInput)?;
        tag.copy_from_slice(&result);
        Ok(())
    }

    fn decrypt(
        ctx: &Self::Context,
        nonce: &[u8; 12],
        aad: &[u8],
        buffer: InOutBuf<'_, '_, u8>,
        tag: &[u8; 16],
    ) -> Result<(), Error> {
        ctx.decrypt_in_place_detached(
            nonce.into(),
            aad,
            buffer.into_out_with_copied_in(),
            tag.into(),
        )
        .map_err(|_| Error::InvalidSignature)
    }
}
embassy_crypto::aes256_gcm_impl!(ErasingGcm);

#[cfg(test)]
mod tests {
    use embassy_crypto::driver::Aes256Gcm as _;

    use super::*;
    #[test]
    fn driver_supports_separate_input_and_output() {
        let ctx = ErasingGcm::init(&[0; 32]);
        let input = [0; 16];
        let mut ciphertext = [0xff; 16];
        let mut tag = [0; 16];
        ErasingGcm::encrypt(
            &ctx,
            &[0; 12],
            b"aad",
            InOutBuf::new(&input, &mut ciphertext).unwrap(),
            &mut tag,
        )
        .unwrap();
        let mut output = [0xff; 16];
        ErasingGcm::decrypt(
            &ctx,
            &[0; 12],
            b"aad",
            InOutBuf::new(&ciphertext, &mut output).unwrap(),
            &tag,
        )
        .unwrap();
        assert_eq!(output, input);
        assert_eq!(input, [0; 16]);
    }

    #[test]
    fn typed_sec1_parser_preserves_curve_oid_validation() {
        // Public fixture scalar 1 with explicit secp384r1 parameters.
        let mut der = [0; 64];
        der[..7].copy_from_slice(&[0x30, 0x3e, 0x02, 0x01, 0x01, 0x04, 0x30]);
        der[54] = 1;
        der[55..].copy_from_slice(&[0xa0, 0x07, 0x06, 0x05, 0x2b, 0x81, 0x04, 0x00, 0x22]);
        assert!(matches!(load_client_key(&der).unwrap(), embedded_tls::PrivateKey::EcdsaP384(_)));
        assert!(embedded_tls::PrivateKey::from_sec1_der(&der).is_ok());
        der[63] = 0x23; // Different OID, identical scalar length.
        assert!(load_client_key(&der).is_err());
        // This control documents why the wrapper must retain the typed parser.
        assert!(embedded_tls::PrivateKey::from_sec1_der(&der).is_ok());
    }
    #[test]
    fn p384_ecdh_agrees_and_rejects_invalid_peer() {
        let _serial = super::super::tests::host_crypto();
        use embassy_crypto::p384::{
            PublicKey,
            SecretKey,
        };
        let a = SecretKey::generate().unwrap();
        let b = SecretKey::generate().unwrap();
        let public_a = a.public_key().unwrap();
        let public_b = b.public_key().unwrap();
        assert_eq!(
            a.diffie_hellman(&public_b).unwrap().as_bytes(),
            b.diffie_hellman(&public_a).unwrap().as_bytes()
        );
        let invalid = PublicKey::from_xy(&[0; 48], &[0; 48]);
        assert!(a.diffie_hellman(&invalid).is_err());
    }
    #[test]
    fn p384_signs_and_rejects_changed_digest() {
        let _serial = super::super::tests::host_crypto();
        let key = embassy_crypto::p384::SigningKey::generate().unwrap();
        let digest = embassy_crypto::Sha384::digest(b"public migration fixture");
        let signature = key.sign_prehash(&digest).unwrap();
        let public = key.verifying_key().unwrap();
        public.verify_prehash(&digest, &signature).unwrap();
        let mut bad = digest;
        bad[0] ^= 1;
        assert!(public.verify_prehash(&bad, &signature).is_err());
    }
}

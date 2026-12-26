//! Rustls provider over Knytos' existing portable crypto operations.
//!
//! Only TLS 1.3 AES-256-GCM/SHA-384, P-384 ECDH and P-384/SHA-384 ECDSA.
//! Hash/HMAC state uses Knytos' erasing owners. The embedding domain
//! supplies the pinned Embassy P-384/RNG drivers.
//! RNG callbacks are infallible: the domain's existing entropy owner must abort
//! on unavailable entropy, never invent bytes or replay accepted work.

use alloc::{
    boxed::Box,
    sync::Arc,
    vec,
    vec::Vec,
};
use core::fmt;

use aes_gcm::{
    AeadInPlace,
    KeyInit,
};
use embassy_crypto::p384 as ec;
use p384::pkcs8::{
    DecodePrivateKey,
    EncodePublicKey,
};
use rustls::{
    CipherSuite,
    CipherSuiteCommon,
    ConnectionTrafficSecrets,
    ContentType,
    Error,
    NamedGroup,
    ProtocolVersion,
    SignatureAlgorithm,
    SignatureScheme,
    SupportedCipherSuite,
    Tls13CipherSuite,
    crypto::{
        self,
        ActiveKeyExchange,
        CryptoProvider,
        KeyProvider,
        SecureRandom,
        SharedSecret,
        SupportedKxGroup,
        WebPkiSupportedAlgorithms,
        cipher::{
            AeadKey,
            InboundOpaqueMessage,
            InboundPlainMessage,
            Iv,
            MessageDecrypter,
            MessageEncrypter,
            OutboundOpaqueMessage,
            OutboundPlainMessage,
            PrefixedPayload,
            Tls13AeadAlgorithm,
            UnsupportedOperationError,
            make_tls13_aad,
        },
    },
    pki_types::{
        AlgorithmIdentifier,
        InvalidSignature,
        PrivateKeyDer,
        SignatureVerificationAlgorithm,
        SubjectPublicKeyInfoDer,
        alg_id,
    },
    sign::{
        Signer,
        SigningKey,
    },
};
use sha2::{
    Digest,
    Sha384,
};
use zeroize::Zeroizing;

// Match knytos_launch's HMAC ownership contract. RustCrypto's SHA-384
// zeroize feature erases both the hash state and partial block. Keep the
// normalization block and intermediate digests in erasing owners as well.
fn finish_hash(hash: Sha384) -> Zeroizing<[u8; 48]> {
    let mut output = Zeroizing::new([0; 48]);
    hash.finalize_into((&mut *output).into());
    output
}

#[derive(Clone)]
struct HmacSha384 {
    inner: Sha384,
    outer: Sha384,
}

// Both fields are checked below, including for abandoned clones.
impl zeroize::ZeroizeOnDrop for HmacSha384 {}

impl HmacSha384 {
    fn new(key: &[u8]) -> Self {
        let mut block = Zeroizing::new([0u8; 128]);
        if key.len() > block.len() {
            let hash = finish_hash(Sha384::new_with_prefix(key));
            block[..48].copy_from_slice(&*hash);
        } else {
            block[..key.len()].copy_from_slice(key);
        }
        for byte in block.iter_mut() {
            *byte ^= 0x36;
        }
        let inner = Sha384::new_with_prefix(&block[..]);
        for byte in block.iter_mut() {
            *byte ^= 0x36 ^ 0x5c;
        }
        let outer = Sha384::new_with_prefix(&block[..]);
        Self {
            inner,
            outer,
        }
    }

    fn update(&mut self, bytes: &[u8]) {
        self.inner.update(bytes);
    }

    fn finalize(mut self) -> Zeroizing<[u8; 48]> {
        let inner = finish_hash(self.inner);
        self.outer.update(&inner[..]);
        finish_hash(self.outer)
    }
}

// One link-time SHA-384/HMAC backend serves both TLS adapters, including
// Embassy's opaque transcript/HKDF contexts. Each opaque destructor forwards
// to the concrete erasing owner. Do not also register the stock hash drivers.
struct ErasingSha384;
impl embassy_crypto::driver::Sha384 for ErasingSha384 {
    type Context = Sha384;

    fn init() -> Self::Context {
        Sha384::new()
    }

    fn update(ctx: &mut Self::Context, bytes: &[u8]) {
        ctx.update(bytes);
    }

    fn finalize(ctx: Self::Context, out: &mut [u8; 48]) {
        let digest = finish_hash(ctx);
        out.copy_from_slice(&*digest);
    }
}
embassy_crypto::sha384_impl!(ErasingSha384);

struct ErasingHmacSha384;
impl embassy_crypto::driver::HmacSha384 for ErasingHmacSha384 {
    type Context = HmacSha384;

    fn init(key: &[u8]) -> Self::Context {
        HmacSha384::new(key)
    }

    fn update(ctx: &mut Self::Context, bytes: &[u8]) {
        ctx.update(bytes);
    }

    fn finalize(ctx: Self::Context, out: &mut [u8; 48]) {
        let tag = ctx.finalize();
        out.copy_from_slice(&*tag);
    }
}
embassy_crypto::hmac_sha384_impl!(ErasingHmacSha384);

// Match the already-qualified TLS client's destructor selection. ring remains
// a host-test dependency; kernel/service builds use this erasing owner.
#[cfg(all(target_os = "none", target_arch = "x86_64", not(polyval_force_soft)))]
compile_error!("management TLS requires the erasing software POLYVAL backend");

#[cfg(any(target_arch = "aarch64", all(target_arch = "x86_64", target_os = "none")))]
const _: () = {
    assert!(core::mem::needs_drop::<polyval::Polyval>());
    assert!(core::mem::needs_drop::<ghash::GHash>());
};

const _: fn() = || {
    fn erases<T: zeroize::ZeroizeOnDrop>() {}
    erases::<aes::Aes256>();
    erases::<aes::Aes256Enc>();
    erases::<aes::Aes256Dec>();
    erases::<Sha384>();
    erases::<HmacSha384>();
    erases::<<ErasingSha384 as embassy_crypto::driver::Sha384>::Context>();
    erases::<<ErasingHmacSha384 as embassy_crypto::driver::HmacSha384>::Context>();
};

pub(super) fn provider() -> CryptoProvider {
    CryptoProvider {
        cipher_suites: vec![SupportedCipherSuite::Tls13(&Tls13CipherSuite {
            common: CipherSuiteCommon {
                suite: CipherSuite::TLS13_AES_256_GCM_SHA384,
                hash_provider: &Hash,
                // RFC 8446 section 5.5 / Rustls's AES-256-GCM suite policy.
                confidentiality_limit: 1 << 24,
            },
            hkdf_provider: &crypto::tls13::HkdfUsingHmac(&Hmac),
            aead_alg: &Aead,
            quic: None,
        })],
        kx_groups: vec![&P384],
        signature_verification_algorithms: WebPkiSupportedAlgorithms {
            all: &[&VerifyP384],
            mapping: &[(SignatureScheme::ECDSA_NISTP384_SHA384, &[&VerifyP384])],
        },
        secure_random: &Random,
        key_provider: &Keys,
    }
}

#[derive(Debug)]
struct Random;
impl SecureRandom for Random {
    fn fill(&self, bytes: &mut [u8]) -> Result<(), rustls::crypto::GetRandomFailed> {
        embassy_crypto::rng_fill_bytes(bytes);
        Ok(())
    }
}

struct Hash;
impl crypto::hash::Hash for Hash {
    fn start(&self) -> Box<dyn crypto::hash::Context> {
        Box::new(HashContext(Sha384::new()))
    }

    fn hash(&self, bytes: &[u8]) -> crypto::hash::Output {
        let digest = finish_hash(Sha384::new_with_prefix(bytes));
        crypto::hash::Output::new(&*digest)
    }

    fn output_len(&self) -> usize {
        48
    }

    fn algorithm(&self) -> rustls::crypto::hash::HashAlgorithm {
        rustls::crypto::hash::HashAlgorithm::SHA384
    }
}
struct HashContext(Sha384);
impl crypto::hash::Context for HashContext {
    fn fork_finish(&self) -> crypto::hash::Output {
        let digest = finish_hash(self.0.clone());
        crypto::hash::Output::new(&*digest)
    }

    fn fork(&self) -> Box<dyn crypto::hash::Context> {
        Box::new(Self(self.0.clone()))
    }

    fn finish(self: Box<Self>) -> crypto::hash::Output {
        let digest = finish_hash(self.0);
        crypto::hash::Output::new(&*digest)
    }

    fn update(&mut self, bytes: &[u8]) {
        self.0.update(bytes);
    }
}

struct Hmac;
impl crypto::hmac::Hmac for Hmac {
    fn with_key(&self, key: &[u8]) -> Box<dyn crypto::hmac::Key> {
        Box::new(HmacKey(HmacSha384::new(key)))
    }

    fn hash_output_len(&self) -> usize {
        48
    }
}
struct HmacKey(HmacSha384);
impl crypto::hmac::Key for HmacKey {
    fn sign_concat(&self, first: &[u8], middle: &[&[u8]], last: &[u8]) -> crypto::hmac::Tag {
        let mut context = self.0.clone();
        context.update(first);
        for bytes in middle {
            context.update(bytes);
        }
        context.update(last);
        let tag = context.finalize();
        crypto::hmac::Tag::new(&*tag)
    }

    fn tag_len(&self) -> usize {
        48
    }
}

#[derive(Debug)]
struct P384;
impl SupportedKxGroup for P384 {
    fn start(&self) -> Result<Box<dyn ActiveKeyExchange>, Error> {
        let key = ec::SecretKey::generate().map_err(|_| Error::FailedToGetRandomBytes)?;
        let public = key.public_key().map_err(|_| Error::FailedToGetRandomBytes)?.to_sec1();
        Ok(Box::new(Exchange {
            key,
            public,
        }))
    }

    fn name(&self) -> NamedGroup {
        NamedGroup::secp384r1
    }
}
struct Exchange {
    key: ec::SecretKey,
    public: [u8; 97],
}
impl ActiveKeyExchange for Exchange {
    fn complete(self: Box<Self>, peer: &[u8]) -> Result<SharedSecret, Error> {
        let peer: &[u8; 97] = peer
            .try_into()
            .map_err(|_| Error::PeerMisbehaved(rustls::PeerMisbehaved::InvalidKeyShare))?;
        if peer[0] != 4 {
            return Err(Error::PeerMisbehaved(rustls::PeerMisbehaved::InvalidKeyShare));
        }
        let peer = ec::PublicKey::from_sec1(peer)
            .map_err(|_| Error::PeerMisbehaved(rustls::PeerMisbehaved::InvalidKeyShare))?;
        let secret = self
            .key
            .diffie_hellman(&peer)
            .map_err(|_| Error::PeerMisbehaved(rustls::PeerMisbehaved::InvalidKeyShare))?;
        Ok(SharedSecret::from(&secret.as_bytes()[..]))
    }

    fn pub_key(&self) -> &[u8] {
        &self.public
    }

    fn group(&self) -> NamedGroup {
        NamedGroup::secp384r1
    }
}

#[derive(Debug)]
struct Keys;
impl KeyProvider for Keys {
    fn load_private_key(&self, der: PrivateKeyDer<'static>) -> Result<Arc<dyn SigningKey>, Error> {
        // Keep the typed curve/OID checks used by Knytos' client. The
        // generic Embassy SEC1 parser alone accepts mismatched curve OIDs.
        let key = match &der {
            PrivateKeyDer::Pkcs8(bytes) => {
                p384::SecretKey::from_pkcs8_der(bytes.secret_pkcs8_der()).map_err(|_| ())
            }
            PrivateKeyDer::Sec1(bytes) => {
                p384::SecretKey::from_sec1_der(bytes.secret_sec1_der()).map_err(|_| ())
            }
            _ => return Err(Error::General("management requires a P-384 key".into())),
        }
        .map_err(|_| Error::General("invalid management P-384 key".into()))?;
        let scalar = Zeroizing::new(key.to_bytes());
        let signing = ec::SigningKey::from_bytes((&*scalar).into())
            .map_err(|_| Error::General("invalid management scalar".into()))?;
        let public = key
            .public_key()
            .to_public_key_der()
            .map_err(|_| Error::General("invalid management public key".into()))?
            .as_bytes()
            .to_vec();
        Ok(Arc::new(Key {
            signing,
            public,
        }))
    }
}

struct Key {
    signing: ec::SigningKey,
    public: Vec<u8>,
}
impl fmt::Debug for Key {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str("ManagementP384Key")
    }
}
impl SigningKey for Key {
    fn choose_scheme(&self, offered: &[SignatureScheme]) -> Option<Box<dyn Signer>> {
        offered
            .contains(&SignatureScheme::ECDSA_NISTP384_SHA384)
            .then(|| Box::new(P384Signer(self.signing.clone())) as Box<dyn Signer>)
    }

    fn algorithm(&self) -> SignatureAlgorithm {
        SignatureAlgorithm::ECDSA
    }

    fn public_key(&self) -> Option<SubjectPublicKeyInfoDer<'_>> {
        Some(self.public.as_slice().into())
    }
}
struct P384Signer(ec::SigningKey);
impl fmt::Debug for P384Signer {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str("ManagementP384Signer")
    }
}
impl Signer for P384Signer {
    fn sign(&self, message: &[u8]) -> Result<Vec<u8>, Error> {
        let signature = self
            .0
            .sign_prehash(&finish_hash(Sha384::new_with_prefix(message)))
            .map_err(|_| Error::General("management signing failed".into()))?;
        let signature = p384::ecdsa::Signature::from_slice(&signature.to_bytes())
            .map_err(|_| Error::General("management signature encoding failed".into()))?;
        Ok(signature.to_der().as_bytes().to_vec())
    }

    fn scheme(&self) -> SignatureScheme {
        SignatureScheme::ECDSA_NISTP384_SHA384
    }
}

#[derive(Debug)]
struct VerifyP384;
impl SignatureVerificationAlgorithm for VerifyP384 {
    fn public_key_alg_id(&self) -> AlgorithmIdentifier {
        alg_id::ECDSA_P384
    }

    fn signature_alg_id(&self) -> AlgorithmIdentifier {
        alg_id::ECDSA_SHA384
    }

    fn verify_signature(
        &self,
        public_key: &[u8],
        message: &[u8],
        signature: &[u8],
    ) -> Result<(), InvalidSignature> {
        let public_key: &[u8; 97] = public_key.try_into().map_err(|_| InvalidSignature)?;
        let key = ec::VerifyingKey::from_sec1(public_key).map_err(|_| InvalidSignature)?;
        let signature =
            p384::ecdsa::Signature::from_der(signature).map_err(|_| InvalidSignature)?;
        let signature = ec::Signature::from_bytes((&signature.to_bytes()).into())
            .map_err(|_| InvalidSignature)?;
        key.verify_prehash(&finish_hash(Sha384::new_with_prefix(message)), &signature)
            .map_err(|_| InvalidSignature)
    }
}

struct Aead;
impl Tls13AeadAlgorithm for Aead {
    fn encrypter(&self, key: AeadKey, iv: Iv) -> Box<dyn MessageEncrypter> {
        Box::new(RecordCipher::new(key, iv))
    }

    fn decrypter(&self, key: AeadKey, iv: Iv) -> Box<dyn MessageDecrypter> {
        Box::new(RecordCipher::new(key, iv))
    }

    fn key_len(&self) -> usize {
        32
    }

    fn extract_keys(
        &self,
        _: AeadKey,
        _: Iv,
    ) -> Result<ConnectionTrafficSecrets, UnsupportedOperationError> {
        Err(UnsupportedOperationError)
    }
}
struct RecordCipher {
    cipher: aes_gcm::Aes256Gcm,
    iv: Zeroizing<[u8; 12]>,
}
impl RecordCipher {
    fn new(key: AeadKey, iv: Iv) -> Self {
        let mut nonce = Zeroizing::new([0; 12]);
        nonce.copy_from_slice(iv.as_ref());
        Self {
            cipher: aes_gcm::Aes256Gcm::new_from_slice(key.as_ref())
                .expect("Rustls supplies AES-256 key"),
            iv: nonce,
        }
    }

    fn nonce(&self, sequence: u64) -> Zeroizing<[u8; 12]> {
        let mut nonce = Zeroizing::new(*self.iv);
        for (target, counter) in nonce[4..].iter_mut().zip(sequence.to_be_bytes()) {
            *target ^= counter;
        }
        nonce
    }
}
impl MessageEncrypter for RecordCipher {
    fn encrypt(
        &mut self,
        message: OutboundPlainMessage<'_>,
        sequence: u64,
    ) -> Result<OutboundOpaqueMessage, Error> {
        let length = self.encrypted_payload_len(message.payload.len());
        let mut payload = PrefixedPayload::with_capacity(length);
        payload.extend_from_chunks(&message.payload);
        payload.extend_from_slice(&[u8::from(message.typ)]);
        let nonce = self.nonce(sequence);
        let tag = self
            .cipher
            .encrypt_in_place_detached((&*nonce).into(), &make_tls13_aad(length), payload.as_mut())
            .map_err(|_| Error::EncryptError)?;
        payload.extend_from_slice(&tag);
        Ok(OutboundOpaqueMessage::new(
            ContentType::ApplicationData,
            ProtocolVersion::TLSv1_2,
            payload,
        ))
    }

    fn encrypted_payload_len(&self, length: usize) -> usize {
        length + 1 + 16
    }
}
impl MessageDecrypter for RecordCipher {
    fn decrypt<'a>(
        &mut self,
        mut message: InboundOpaqueMessage<'a>,
        sequence: u64,
    ) -> Result<InboundPlainMessage<'a>, Error> {
        let length = message.payload.len();
        if length < 17 {
            return Err(Error::DecryptError);
        }
        let nonce = self.nonce(sequence);
        let (ciphertext, tag) = message.payload.split_at_mut(length - 16);
        self.cipher
            .decrypt_in_place_detached(
                (&*nonce).into(),
                &make_tls13_aad(length),
                ciphertext,
                (&*tag).into(),
            )
            .map_err(|_| Error::DecryptError)?;
        message.payload.truncate(length - 16);
        message.into_tls13_unpadded_message()
    }
}

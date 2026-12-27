//! Prepare management credentials against the one selected kernel policy.
//! Only ciphertext is a build input; the recipient never enters an EL0 profile.

use knytos_launch::management::sealed::PreparedProfile;

pub(super) fn prepare(
    trust: &mut super::admission::PreparedBootTrust,
) -> Result<Option<PreparedProfile>, knytos_launch::management::sealed::Error> {
    #[cfg(feature = "boot_handoff_test")]
    {
        let prepared = trust.handoff_management.take();
        crate::logln!(
            "[boot handoff fixture] management resource consumed: present={}",
            prepared.is_some()
        );
        Ok(prepared)
    }
    #[cfg(all(catten_management_resource, not(feature = "boot_handoff_test")))]
    {
        let resource = include_bytes!(env!("KNYTOS_MANAGEMENT_TLS_RESOURCE_FILE"));
        trust.management_profile(resource).map(Some)
    }
    #[cfg(not(any(catten_management_resource, feature = "boot_handoff_test")))]
    {
        let _ = trust;
        Ok(None)
    }
}

// Extended signed C/ERTS cohort: 133 distinct deployments remain desired.
// This opt-in capacity changes no default, sponsorship or retirement policy.
use super::{
    DEFAULT,
    Local,
    Policy,
};
pub(super) const POLICY: Policy = Policy {
    name: "deployment-campaign-256",
    local: Local {
        deployed_domains: 256,
        ..DEFAULT.local
    },
    ..DEFAULT
};

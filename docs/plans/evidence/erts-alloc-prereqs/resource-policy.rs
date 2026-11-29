// Signed C/ERTS campaigns keep each distinct deployment desired until the guest
// ends, including domains whose C entry point already exited or aborted.
// Keep all other capacities and original-charge/retirement policies unchanged.
use super::{
    DEFAULT,
    Local,
    Policy,
};

pub(super) const POLICY: Policy = Policy {
    name: "deployment-campaign-128",
    local: Local {
        deployed_domains: 128,
        ..DEFAULT.local
    },
    ..DEFAULT
};

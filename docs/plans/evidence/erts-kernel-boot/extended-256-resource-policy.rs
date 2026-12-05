// Extended signed C/ERTS cohort: deployments remain desired after C exit.
// 256 domains * nine loader CQs require 2304 ordinary queue slots. Keep
// additional ordinary headroom and a separate trusted reserve, with backing
// bytes scaled alongside count. No default or charge/retirement rule changes.
use super::{
    DEFAULT,
    Local,
    Memory,
    Policy,
    Pool,
    Scoped,
};
pub(super) const POLICY: Policy = Policy {
    name: "deployment-campaign-256",
    local: Local {
        deployed_domains: 256,
        ..DEFAULT.local
    },
    // The combined OTP kernel uses the extended contiguous heap window.
    // Frames still commit on demand with the same generation-owned charges.
    memory: Memory {
        heap_initial_pages: 4096,
        heap_domain_pages: 4096,
        ..DEFAULT.memory
    },
    completion_queues: Scoped {
        pool: Pool {
            total: [4096, 8 * 1024 * 1024],
            ordinary: [3072, 6 * 1024 * 1024],
        },
        ..DEFAULT.completion_queues
    },
    ..DEFAULT
};

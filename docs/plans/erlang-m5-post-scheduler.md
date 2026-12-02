# M5 post-scheduler startup

Select `--native-post-scheduler` after `--native-scheduler-layout`. Share the
next actual `erl_init` sequence: late time setup, unbound CPU topology, GC
initialization, late allocator setup and heap-minimum normalization.

## Acceptance

- Compile the complete initialization, topology and GC modules and fixture with
  strict warnings. Preserve nonnative behavior, link the actual providers and
  remove each omission provider from every dependency archive.
- Require the completed idle layout and zero registered progress participants.
  Fence each constructor before mutation. Keep the actual fallback topology:
  no discovery or binding, no reader map, one counter group and its unused real
  callback. Retain private callback backing if map allocation rejects.
- Initialize the actual heap-size table, normal/dirty GC statistics, dirty GC
  mutex and request pool. Normalize actual global heap minima. Inspect complete
  idle structures without invoking callbacks, allocating process heaps or GC.
- Exercise every heap-size boundary and both documented offsets, including
  the last valid size. Reject invalid offsets/upper bounds before table access.
  A native worker reads the immutable table with null scheduler TSD and joins
  exactly; progress and scheduler layout stay unchanged.
- Test repeat, worker, missing-layout and direct out-of-order entry; topology
  lock/map/callback/group-map rejection; dirty GC mutex/request-pool rejection;
  invalid heap lookup; and still-rejected managed registration. Retain the
  accepted timer, original backing and held lock through terminal failure.
- Run fifteen new cases, then all 255 fixtures and three controls in one fresh
  SMP=2 rolling guest. Keep the existing 96 MiB disk, policy and original
  deadlines. Require confirmed receipt-owned retirement between generations,
  verify every staged image and persisted payload, and check the exact bitmap.

Success emits INFO `erts.startup.post`. Scheduler execution, CPU discovery and
binding, active GC/statistics requests, managed callbacks, atom/emulator startup,
BEAM execution, periodic clock refresh and orderly OTP shutdown remain open.

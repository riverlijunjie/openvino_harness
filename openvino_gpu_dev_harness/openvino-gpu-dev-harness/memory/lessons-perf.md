# Performance measurement and profiling

### L-PERF-01 Cache flushes must be read-only
tags: microbenchmark, cache, measurement
Symptom: A kernel that flushed the cache by writing a large buffer left dirty lines whose write-back landed inside the timed kernel, inflating every variant by tens of microseconds (well over 50% on a sub-100 us kernel).
Action: Flush with a read-only kernel over a buffer several times larger than L2; rotate several copies of the weight buffers; use about 10 warmup and ≥500 timed iterations; interleave A/B as ABBA across processes; measure the reference (e.g. benchdnn with cold-cache weights) in the same session.
Source: distilled from earlier harness runs (measured)

### L-PERF-02 GPU clocks cannot be locked
tags: frequency, noise
Symptom: Without root, the GPU clock drifted over a wide range (hundreds of MHz) during measurements.
Action: Sample sysfs act_freq and report it; decide with interleaved A/B and overlapping intervals rather than a single mean; report mean/median/high percentiles and raw samples; confirm the GPU is idle with `xpu-smi` before starting, and run GPU tests serially.
Source: distilled from earlier harness runs (measured)

### L-PERF-03 How to run an end-to-end A/B
tags: llm_bench, A/B
Action: Use llm_bench with identical prompt lengths (e.g. 128/1024/4096), ≥16 iterations, ON/OFF interleaved; switch the same binary with an env flag; the criterion is "the ON interval does not overlap the baseline". For kernel profiling follow L-PERF-08: report the top10 for prefill and for decode #30.
Source: distilled from earlier harness runs; harness rule (top10 profiling)

### L-PERF-04 unitrace needs --opencl
tags: unitrace, profiling
Symptom: Without `--opencl`, OCL kernel times are not visible.
Action: Collect kernel device time with `unitrace --opencl ...`; use cliloader as a cross-check; build benchdnn from the oneDNN submodule bundled with the plugin so it matches the model's oneDNN.
Source: distilled from earlier harness runs (remote environment reports)

### L-PERF-05 How to use the roofline
tags: roofline
Action: Decode is usually bandwidth-bound (use the bytes-moved / memory-bandwidth lower bound), prefill is usually compute-bound (use peak XMX throughput). The roofline is an upper-bound reference and is labeled `estimated`; any assumed peak (e.g. an INT8 TOPS figure not from a spec sheet) must be stated as an assumption. Once the top decode kernels reach roughly 85–90% of the memory bandwidth, the remaining gain is usually in host/launch gaps between kernels, not in the kernels themselves.
Source: distilled from earlier harness runs (derived + measured)

### L-PERF-06 Quantify the baseline before designing
tags: baseline, roofline
Symptom: Baseline measurements showed some kernels far from their bandwidth bound (e.g. one projection at about two thirds of bandwidth) while others were already close; a design started without this would have targeted the wrong kernel.
Action: Measure the baseline against the roofline first, pick the kernel farthest from its bound as the target, then design.
Source: distilled from earlier harness runs (measured)

### L-PERF-07 Hardware counters may be unavailable
tags: vtune, counters
Symptom: XMX/XVE hardware counters could not be collected in the environment.
Action: Confirm at the start whether VTune/counters work; without root, first try the cliloader MDAPI method in L-PERF-09; if counters are still unavailable, list them under "unvalidated" in the report and never pass off derived numbers as measured.
Source: distilled from earlier harness runs

### L-PERF-08 Kernel profiling reports the top10; optimize only kernels with >10% share and headroom
tags: profiling, top10, kernel, optimization-scope
Symptom: Looking only at the top3 can miss kernels with a sizeable share; it is also easy to waste time on kernels already near the bandwidth bound or fixed inside oneDNN.
Action: Report the top10; for each kernel with >10% share compare against the roofline/bandwidth/compute bound and decide whether it can be fused/eliminated or is fixed by the library; stop after writing the reason when there is no headroom; kernels with ≤10% are only recorded. On the dashboard use `kernels --note RANK=<verdict>`.
Source: harness rule; distilled from earlier harness runs (top decode kernels already at 85–90% of bandwidth, remaining gain in host gaps)

### L-PERF-09 Reproducing cold storage reads without privileges, and MDAPI/unitrace collection tricks
tags: NVMe, pagecache, cgroup, cliloader, mdapi, unitrace
Symptom: On large-RAM hosts the OS page cache absorbs model file reads (a prefill can touch most of the weights), so calling FADV_DONTNEED only before the process still turns later "storage" reads into RAM hits. With a high `perf_event_paranoid`, non-root VTune GPU engine tables are empty. unitrace JSON occasionally contains NUL/control characters (e.g. in the device name) that break parsing.
Action: Use POSIX_FADV_DONTNEED on every run together with `systemd-run --user --scope -p MemoryMax=<limit> -p MemorySwapMax=0` to cap the page cache, and confirm real reads from the sector deltas in `/sys/block/<dev>/stat`. When `dev.xe.observation_paranoid=0`, collect real GPU memory bandwidth and XVE metrics with `cliloader --mdapi-ebs --mdapi-group ComputeBasic`. Strip 0x00–0x1f control characters with a regex before parsing unitrace JSON, and cut step boundaries on an unambiguous per-step kernel (e.g. the large LM-head GEMM).
Source: distilled from earlier harness runs (measured)

### L-PERF-10 Two-scope GPU memory measurement with a driver-cache control
tags: memory, footprint, fdinfo, peak, NEO, measurement
Symptom: GenAI uses its own internal singleton Core, so an external ov.Core cannot read its GPU_MEMORY_STATISTICS (which only report current values anyway). The driver scope (fdinfo) is dominated by the NEO USM reuse cache: freed blocks stay in the driver and are reused by later allocations of a suitable size, so compile-time transients become permanent steps in fdinfo and ON/OFF peak differences are partly absorbed, appearing smaller than in the plugin scope. OV_VERBOSE=4 tracing changes timing, shifting fdinfo at the same point by a noticeable amount.
Action: Measure both scopes: the plugin scope from the OV_VERBOSE=4 Allocate/Free (current;max) trace, taking the peak of simultaneously resident usm_device + cl_mem; the driver scope by sampling `drm-resident-vram0` from xe `/proc/<pid>/fdinfo` every ~5 ms from an external process, de-duplicated by client-id. Never compare traced and untraced runs. As a diagnostic control only, use `NEOReadDebugKeys=1 EnableDeviceUsmAllocationPool=0 ExperimentalEnableDeviceAllocationCache=0` to separate plugin demand from the driver cache. Correct fdinfo thresholds in the design for the amount absorbed by the driver. Use random tokens to avoid the prefix cache and warm up the kernel cache first. Measure the peak, not just the current value (L-TEST-03).
Source: distilled from earlier harness runs (measured)

### L-PERF-11 Splitting unitrace traces with network markers and proving ON/OFF kernel equivalence
tags: unitrace, network_marker, mdapi, cliloader, top10, profiling
Symptom: Splitting llm_bench steps on LM-head pulses is error-prone; same-named gemm kernels cannot be told apart; under profiling, wall-time/TPOT differences amplify host-side differences (a decode window could differ by milliseconds in wall time while the profiled TPOT differed by only a fraction of a millisecond).
Action: Use `OV_GPU_NETWORK_MARKER=1` with `unitrace --opencl -d -v --chrome-kernel-logging`: marker kernels come in pairs; for example with `llm_bench -n 1 -ic 32`, prefill was the 33rd pair and decode #30 the 63rd pair (re-verify for the current version and settings), then cross-check with the LM-head pulses. `-v` keeps gws/lws to distinguish same-named kernels. `cliloader --mdapi-ebs --mdapi-group ComputeBasic` gives per-kernel bytes/XVE without root (EBS serializes kernels, so its GpuTime is only indicative). To prove "kernels unchanged", diff the kernel name → call count map of the full ON vs OFF trace. Use device time only, never profiled wall time.
Source: distilled from earlier harness runs (measured)

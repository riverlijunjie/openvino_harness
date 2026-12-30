# GPU Performance and Roofline Report

- Agent/date:
- OpenVINO commit:
- Remote execution host/OS/checkout:
- Validated source commit/hash:
- GPU/device/driver/OS:
- Confirmation that no other GPU work is running:

## Goal and baseline

- Target kernel/primitive/model:
- shape / dtype / layout / batch / workload:
- Version A and version B:
- Timed region (kernel event / pipeline / host):

## Roofline parameters and sources

| Parameter | Value/unit | Source (measured/spec) | Notes |
|---|---:|---|---|

## Measurement protocol

- Warmup:
- Sample count:
- Execution order:
- Cache policy:
- Synchronization/allocation inside the timed region:
- Raw logs:

## A/B results

| shape | A mean/median/p90 (ms) | B mean/median/p90 (ms) | speedup | Correctness re-check | Notes |
|---|---:|---:|---:|---|---|

## Profiling (VTune / unitrace)

- Tool and version:
- Collection command and metric groups:
- Raw results/remote path:

| kernel | Time share | XMX utilization | XVE active/stall/idle | GPU memory bandwidth | L3/SLM hit/bandwidth | TLB miss | occupancy | Bottleneck verdict |
|---|---:|---:|---|---:|---|---:|---:|---|

## Bottleneck / roofline analysis

## Optimization rounds and regressions

## Conclusions, scope and unvalidated items

> Only measurements on the target hardware may be called measured; a theoretical roofline is not a promise of achievable performance.

## Skills/memory consulted

- Search commands/keywords:
- Skills/agents/policies used (path, purpose):
- Not used and why:
- Memory entry IDs hit:

## Lessons to capture

- (Good practices / pitfalls hit / assumptions refuted; give the evidence source and label; write "None" if there are none)

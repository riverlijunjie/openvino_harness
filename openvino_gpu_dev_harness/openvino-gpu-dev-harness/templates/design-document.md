# Design

- Status: DRAFT / IN REVIEW / APPROVED
- Requirement/issue:
- Author/date:
- OpenVINO baseline commit:
- Review report:

## 1. Problem statement, user-visible behavior, scope and non-goals

## 2. Current behavior and code evidence

## 3. Requirement gaps and invariants that must be preserved

## 4. Candidate approaches and trade-offs

| Approach | Pros | Cost/risk | Verdict |
|---|---|---|---|

## 5. Selected design

### Modules/interfaces/data structures

### Execution path and dispatch

### Capability gating, error handling and fallback

### Lifetime, memory, concurrency and build registration

### Default behavior, compatibility and rollback switch

### Modifying existing OpenCL kernels (if applicable; allowed, but must not cause regressions)

| Modified kernel (file/entry) | All users (primitive/impl, JIT variants, dtype/layout, platform) | How the change is isolated | Correctness regression (full existing unit test set) | Performance regression (non-target shape/dtype A/B) |
|---|---|---|---|---|

### Reusable OpenVINO logic and similar implementations

| Target logic | Helpers/implementations/tests examined | Decision (reuse/no reuse) | Reason for not reusing / similar reference | Evidence path |
|---|---|---|---|---|

### Naming and style references

- Neighboring implementations/conventions in the target directory:
- OpenVINO skills/instructions to follow:

## 6. Correctness validation plan

| Scenario | Oracle/expected | Tolerance rationale | Test location |
|---|---|---|---|

## 7. Performance validation plan

- Remote validation machine/OS/toolchain/checkout:
- Remote execution path and source identity check (commit/hash):
- Device/driver:
- Workload/shape/dtype:
- Baseline and timed region:
- Warmup/sample count/statistics:
- Profiling tool (VTune/unitrace) and metrics of interest (XMX/XVE/memory/TLB):
- Pipeline test (llm_bench `benchmark.py` command, top10 kernels for prefill/decode #30 and optimization headroom of kernels with >10% share):
- Roofline parameter sources:
- Success/rollback thresholds:

## 8. Implementation steps and file impact

> Builds and all validation commands must run on the designated remote machine; without a remote validation environment keep this BLOCKED and do not substitute local results.

## 9. Risks, dependencies, open questions

## 10. Evidence labels and references

> The design must pass the independent reviewer; production code must not be modified without design approval.

## Skills/memory consulted

- Search commands/keywords:
- Skills/agents/policies used (path, purpose):
- Not used and why:
- Memory entry IDs hit:

## Lessons to capture

- (Good practices / pitfalls hit / assumptions refuted; give the evidence source and label; write "None" if there are none)

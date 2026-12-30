# Phase Acceptance Gates

Each status can only be `PASS`, `PASS WITH CONDITIONS`, `BLOCKED` or `NOT RUN`. The orchestrator must never treat `NOT RUN` as passed.

| Gate | Pass condition | If not met |
|---|---|---|
| G0 Request/environment | Target behavior, repository/branch, scope and acceptance criteria are clear; the remote validation machine, OS/GPU/driver/toolchain, remote checkout/execution path and secure access method are designated; performance tasks have target hardware/workload; missing items are filled with recommended defaults and labeled as assumptions | Do not ask the user: fill gaps with recommended options; mark gates that depend on genuinely unavailable resources (e.g. the remote machine) as blocked; never fall back to local builds/validation |
| G1 Research/current state/remote env | The materials, industry and local code analysis reports are in place, key conclusions have sources, gaps and unknowns are summarized; the remote environment report confirms the remote checkout, build and validation are usable | Chase missing evidence before starting the design; if the remote environment is `BLOCKED`, design may proceed but G4 and later must not pass |
| G2 Design | The design document covers interfaces, fallback, numeric semantics, test/performance plans, risks and rollback | Design agent revises |
| G3 Independent design review | The reviewer returns `PASS`, or every condition is closed and re-reviewed | Implementation is forbidden |
| G4 Implementation/correctness | The approved design is implemented; build and the relevant unit tests/numeric references/boundary cases actually ran and passed on the designated remote machine; if an existing OpenCL kernel was modified, the full existing unit test set of every primitive using that kernel shows no new failures before vs after the change | Fix or revert the change, or mark blocked; local builds/tests must not substitute |
| G5 Performance | Same-input baseline/A-B, measurement protocol and raw samples exist on the target remote GPU; hot kernels have XMX/XVE/memory/TLB metrics collected with VTune/unitrace and a bottleneck verdict; if an existing OpenCL kernel was modified, the A/B for non-target shapes/dtypes shows no regression beyond noise; no fabricated values | Without remote hardware report only blocked/derived results and never claim performance passed; on regression fix or revert |
| G6 Pipeline | A real model runs reproducibly on the designated remote machine through the GenAI pipeline (prefer llm_bench `benchmark.py`); accuracy/functionality and performance targets are judged separately; the top10 kernel shares for prefill and the 30th decode step (decode #30), collected with unitrace/VTune, are given together with the split method, and every kernel with >10% share has an optimization headroom verdict | Locate the issue and iterate, or mark blocked; if a kernel with >10% share has optimization headroom, go back to performance optimization |
| G7 Code verification | OpenVINO style/naming, compliance with in-repo skills/policies, design consistency, diff, format/static analysis and tests are all checked; every executable validation command ran on the designated remote machine | Address the issues and re-run the affected gates remotely |
| G8 Closeout | After G7 `PASS`, a commit containing only this task's reviewed files has been created in the designated remote checkout and the remote host/checkout/hash/file list is recorded; no push; `report/workflow-report.md` is complete and the dashboard records the final verdict with data consistent with the report; this task's lessons are written to memory with a new case summary, `memory_tool.py check` reports no errors, a manual read-through finds no contradictory/conflicting entries, and the result is recorded in the report's "Memory updates" section | If G7 did not pass or the remote commit safety conditions are not met, mark G8 `BLOCKED` and report; do not push |

## Hard constraints on remote validation and code reuse

- All builds, unit/integration/E2E tests, clang-format/clang-tidy, static analysis, benchmarks and other validation must run on the remote machine designated by the user. The local machine may be used for reading, editing and diff review, but local command results must never serve as build/validation gate evidence; if the remote environment is unavailable the gate is `BLOCKED` and no local fallback is allowed.
- If the editing tree and the remote build tree are separate, first check the branch, commit and dirty state of the remote checkout; sync only this task's changes and do not overwrite existing remote files/changes. Record the synced files, source commit/hash, remote commands, the host that actually executed them and the log paths, and confirm that validation targets exactly this source.
- Before adding or changing logic, code analysis/design/implementation must first search OpenVINO for reusable helpers, common paths and similar implementations. If nothing is reusable, record the location of the closest similar code, what can be borrowed from it and why it cannot be reused directly.
- Naming, formatting, interface/header organization and directory style follow the neighboring OpenVINO code of the target module, in-repo skills/policies (`.agents`/`.claude`/`.github`, `AGENTS.md`/`CLAUDE.md`) and applicable standards skills; do not introduce a naming scheme inconsistent with existing conventions.
- Modifying existing OpenCL kernels is allowed, and "do not modify existing kernels" must not be treated as a default constraint; but SKILL.md §2.4 (Modifying existing OpenCL kernels) must be followed: impact analysis, isolated changes, and correctness plus performance regression validation, with no regressions.
- Code is always cloned from `https://github.com/openvinotoolkit/openvino.git` and `https://github.com/openvinotoolkit/openvino.genai.git`.
- Pushing code, branches or tags to any remote repository is forbidden under all circumstances; this workflow never submits PRs automatically either.
- After the G7 code verification verdict is `PASS`, a local commit must be created on the remote machine/checkout designated in `remote/remote-env-report.md`; this workflow rule itself is the user's authorization, so do not ask again or wait for additional approval.
- Before committing, verify the remote branch/HEAD, author/committer identity, staging area and full diff; explicitly stage only this task's files that passed review, and never use `git add -A`. If the index has unrelated staged items, or a file mixes in user changes that cannot be separated, stop and mark `BLOCKED`.
- After committing, get the hash with `git rev-parse HEAD`, record `git status --short` and the committed file list, and update the verification/workflow reports and the dashboard; never run `git push`.

## Evidence labels

- **source fact**: directly observed in the current target repository source; give path/line/commit.
- **derived**: follows from an explicit formula or traceable premises; list the premises.
- **test fact**: the named test, command, environment and result were actually executed.
- **measured**: raw samples and timing protocol on the target hardware; record device, driver, shape, dtype, warmup, iterations, statistics and timed region.
- **assumption**: an unverified hypothesis; must state how to validate it and must not be disguised as a conclusion.

## Minimum performance/accuracy requirements

- Baseline first, then optimize; same inputs and target device; GPU work runs serially; change only one major variable at a time and keep the logs.
- Report mean, median and high percentiles (e.g. p90/p95), sample count, warmup, device and input shape, not just the minimum.
- The roofline uses measured bandwidth/compute or values clearly labeled as spec; it is a reference bound, not a performance promise. If a result exceeds 100%, first investigate the measurement, fusion, caching and how the peak was defined.
- Correctness and performance are judged separately. Numeric tolerances must account for the on-device dtype/algorithm; critical paths cover at least empty/short inputs, alignment boundaries, fallback/capability gating and task-specific edge cases.
- Hardware tests that cannot run are marked `BLOCKED` with the missing dependency/permission/device and the next step; CPU emulation or theoretical estimates must never pose as GPU measurements.
- Profiling runs (VTune/unitrace) are separate from timing runs; times taken under a profiler are only used for kernel shares and hardware metric analysis, never as end-to-end performance conclusions. Report the tool version, collection command and metric groups.
- Pipeline kernel shares: generate at least 31 tokens and report prefill and decode #30 separately; the percentage denominator is all GPU kernel time of that stage, and the basis for the stage split must be stated.

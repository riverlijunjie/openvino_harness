---
name: openvino-gpu-dev-harness
description: "Use when coordinating an end-to-end OpenVINO GPU plugin feature, bug fix, kernel development or performance optimization with multiple specialist agents. Covers online and local research, upstream implementation analysis, OpenVINO code-gap analysis, design and independent review, implementation, roofline-driven optimization, pipeline integration testing, and final code verification. Triggers: OpenVINO GPU plugin, GPU kernel, primitive, CM/OpenCL, MoE, performance regression, roofline, multi-agent development, GPU plugin feature work, performance optimization, code verification."
argument-hint: "Describe the request, OpenVINO checkout, remote build/test machine, target GPU/OS, and acceptance criteria."
---

# OpenVINO GPU Plugin Development Harness

Use this skill together with the orchestrator and worker agents that ship with the harness and are installed into `.github/agents/`. This file defines the phase order, the shared task workspace, the evidence requirements and the acceptance gates. See the [role matrix](./references/role-matrix.md), [acceptance gates](./references/acceptance-gates.md) and [local skill map](./references/local-skill-map.md).

## Scope

Use it for OpenVINO GPU plugin features, bug fixes, kernel/primitive development, model enablement, performance regression analysis and optimization. If the task is a small single-file fix, first decide whether the full multi-agent workflow is needed; do not run the process for its own sake.

## Decision principle: no questions, use recommended options

Neither the orchestrator nor any worker asks the user questions or waits for the user to choose. Wherever a question would be needed, follow the recommended option:

1. **Choosing the recommended option**: consult, in order, what the user request states, the defaults given in this skill and the agent files, existing lessons in the harness memory, and the current state and neighboring implementations of the target repository. Pick the option with the lowest risk, the best verifiability and the closest fit to OpenVINO conventions.
2. **Defaults for missing information**:
   - Repository: clone the latest master (with submodules) from the official URLs.
   - Model: the model named in the request; if none is named, the most representative publicly available model.
   - Acceptance criteria: functionally correct, no regressions in related tests, performance improvements judged by measured same-input A/B.
   - Remote machine: look it up in the user request, local skills and workspace configuration.
   Label all of these defaults as `assumption` and state the basis.
3. **Record**: log every automatic decision with `task_state.py event` and in the workflow report's "Automatic decisions (recommended options)" section, including the decision point, the options, the choice and the reason.
4. **Hard constraints are not relaxed**: no push, build and validation only on the remote machine, no credentials written anywhere, no fabricated data, no overwriting of user changes. Do not invent prerequisites: if a resource truly cannot be obtained (for example no usable remote machine), mark only the affected gates `BLOCKED`, finish all work that does not depend on it, and explain it in the final report instead of stopping to ask.

## 0. Establish the task context

1. Pin down the request, the affected features/models, the OpenVINO repository path and branch (when a download is needed, clone `https://github.com/openvinotoolkit/openvino.git` and `https://github.com/openvinotoolkit/openvino.genai.git` with submodules), the target remote machine (OS/GPU/driver/build environment), the remote checkout and execution paths, the secure access method, correctness criteria, performance baseline and target, and the allowed scope of change. Fill missing items with recommended values per the decision principle above and label them as assumptions. Without a usable remote validation machine, mark the build/validation gates `BLOCKED`; never switch to local builds or tests.
2. Read the current state of the target repository, its Git status and any uncommitted user changes; never reset, clean, overwrite or pull existing changes into the task.
3. The orchestrator creates the task workspace:
   `python3 <skill-root>/scripts/init_task.py --work-root <persistent work root> --slug <short-task-name> [--model-family claude|gemini] [--model-override AGENT=TIER|FAMILY:TIER]`. The user picks the model family in the request (default: Gemini family). Agents get models by tier — High-1 / High-2 / Medium / Low (the design reviewer uses High-2, the other high-tier roles use High-1; see the [role matrix](./references/role-matrix.md) and `references/model-profiles.json`). The result is written to `model-assignment.md` and the dashboard; delegate according to that table. Two consecutive timeouts of a model call (including one retry) count as a persistent timeout: switch to the fallback model (default: GPT-6.2 sol) and record an event; see "Model timeout fallback" in the role matrix.
   Record the request, target repository path/commit, current environment, non-goals, and the recommended defaults and assumptions used for missing information. The initializer does not clone repositories; record the actual checkout in `source/openvino/README.md` as needed.
4. Discover local skills at runtime, following the procedure in the [local skill map](./references/local-skill-map.md); no skill is assumed to exist, and the harness always brings its own generic skill library (`references/skills/`, catalog in its `README.md`), and a fresh machine may have nothing beyond it and the in-repo skills. Start with an inventory of this machine (`discover_local_skills.py --describe --json > skills/discovery.json`), then search with task keywords. Run the [local skill discovery script](./scripts/discover_local_skills.py) over the configured skill roots (defaults: `~/workspace/frameworks.ai.openvino.llm.prc-skills`, `~/workspace/openvino-gpu-plugin-skills`, `~/workspace/openvino.skills`; override with the `OV_HARNESS_SKILL_ROOTS` environment variable, `os.pathsep`-separated). Then use `--repo <openvino checkout> --repo <openvino.genai checkout>` to list the skills and policies built into the repositories (`.agents/skills`, `.claude/skills`, `.github/skills|agents|instructions`, `.github/copilot-instructions.md`, `AGENTS.md`/`CLAUDE.md`). The script also scans the harness's own skill and agents, and user-level locations such as `~/.claude/{skills,agents,plugins}` and `~/.copilot`. Common options: `--query` keyword (repeatable), `--kind skill|agent|instruction|prompt|policy`, `--limit N` (top N hits per root by relevance), `--describe` (show name/description), `--memory` (also search the harness memory), `--scan-workspace` (scan every project under `OV_HARNESS_WORKSPACE`, default `~/workspace`), `--json` (machine-readable). After filtering by task keywords, read the full instructions of each applicable skill and the assets it references, and record the roots, search terms and selected paths in `skills/selected-skills.md`. When an in-repo policy conflicts with an external skill, the in-repo policy wins. A skill repository may have both `.github/skills` and `.claude/skills` that differ; pick the one matching the runtime and check it, do not assume the mirrors are in sync. If nothing relevant is found, record the search terms and continue with the harness rules, in-repo policies and official documentation; this never blocks a gate. Do not copy skill text, and never write passwords/tokens into the workspace.
5. **Consult the harness memory**: `python3 <skill-root>/scripts/memory_tool.py search --query <keyword>` (e.g. `cache`, `int4`, `dashboard`; `list` shows everything). Write the relevant lessons into "Relevant lessons" in `skills/selected-skills.md` and include the relevant entry IDs when delegating to workers. See [memory/README.md](./memory/README.md).
6. Set up the [evidence ledger](./templates/evidence-ledger.md); label every important conclusion as `source fact`, `derived`, `test fact`, `measured` or `assumption`, with the file/command/data source.
7. Start the live dashboard (see "Live dashboard" below) and give the user its URL.

## Live dashboard

`init_task.py` creates `dashboard/state.json`, `dashboard/metrics.jsonl` and `dashboard/usage.jsonl`. Start the read-only web page locally (it listens on 127.0.0.1 by default; the browser polls every few seconds):

```bash
python3 <skill-root>/scripts/dashboard_server.py --workspace <task-workspace> [--port 8765]
```

The page shows overall progress, the G0–G8 gates, each agent's status and elapsed time, the optimization round, model token usage (totals, per-agent/per-model breakdown, cumulative curve; `task --set token_budget=<n>` shows budget progress), performance metric cards and trend charts (separating measured/derived/estimated), the top-10 kernels of prefill and the 30th decode step (`kernels --note RANK=<headroom verdict>`; every kernel above 10% share needs a verdict), the final result and the event log. All writes go through `scripts/task_state.py` (file lock + atomic replace, safe to call in parallel):

| When | Command |
|---|---|
| Switch model family | `task_state.py models --workspace W --family claude\|gemini [--override AGENT=TIER]` (`--list` shows the tier table) |
| Task info / optimization round | `task_state.py task --workspace W --set remote_host=<alias> --set model=<model> --set loop_round=<n>` |
| Gate change | `task_state.py gate --workspace W --id G4 --status PASS --evidence <report>` |
| Delegate / finish an agent | `task_state.py agent --workspace W --name <agent> --status RUNNING\|DONE\|BLOCKED\|FAILED --output <report>` |
| Performance/accuracy metric | `task_state.py metric --workspace W --name second_token_latency --value 25.6 --unit ms --kind measured --stage opt-1 --source llm_bench --scenario <config>` |
| Top-10 kernels | `task_state.py kernels --workspace W --label opt-1 --stage prefill\|decode_30 --source unitrace --entry <kernel> <calls> <total ms> <share %> ... [--note "1=headroom: only 65% of peak bandwidth"]` (at most 10 `--entry`; rows above 10% share must carry a `--note` with the headroom verdict) |
| Token usage | `task_state.py tokens --workspace W --agent <agent> --input <n> --output <n> [--cached <n>] --model <model> --kind reported\|estimated` |
| Final result and remote commit | `task_state.py final --workspace W --status PASS --summary <one line> --report report/workflow-report.md --commit <hash> --commit-host <alias>` |

Fill `--kind` truthfully: `measured` (measured on target hardware), `derived` (computed from stated premises), `estimated` (estimate/assumption, e.g. theoretical roofline); the page uses only measured values for trends and changes relative to baseline. Token usage `--kind` is filled the same way: use `reported` for usage returned by the runtime/API; when it is not available, estimate from the character count of the delegation prompt and the returned result (about 4 characters per token for English, about 1.5 characters per token for CJK text), mark it `estimated` and state the method in `--note`; `--input` already includes `--cached`. When running under Claude Code, `scripts/usage_ingest.py --workspace W --session <session-id>` can replace estimates with exact usage taken from the session transcripts (dry run by default; `--write` rewrites `usage.jsonl` and keeps the old file as `usage.legacy.jsonl`). Never write credentials, IPs or private paths. To view the page remotely, use VS Code or SSH port forwarding; do not expose it to a shared network with `--allow-remote`.

## 1. Phase 1: parallel research and current-state analysis

The orchestrator calls the following four agents in parallel and gives each of them the same task summary, repository/workspace paths, remote machine information, scope, output file and prohibited actions:

- `gpu-plugin-materials-researcher`: papers, Transformers/Hugging Face model definitions and parameters, forum experience, local skill discovery; writes `research/materials.md`.
- `gpu-plugin-industry-analyst`: analyzes the corresponding implementations in llama.cpp, SGLang and vLLM; writes `research/industry-implementations.md`.
- `openvino-gpu-code-analyst`: local code reading and analysis. First checks whether a usable local OpenVINO checkout exists and downloads one if needed (local is for reading and editing only, never building); analyzes existing capabilities, gaps and affected modules; writes `analysis/openvino-code-analysis.md`.
- `gpu-plugin-remote-env-preparer`: configures the remote machine following local skills, downloads or checks the OpenVINO and OpenVINO GenAI code on the remote, confirms the remote can build and validate, and confirms VTune/unitrace and llm_bench are usable; writes `remote/remote-env-report.md`.

Phase requirements:

- Research conclusions need traceable references (paper DOI/arXiv, upstream repository file/commit, forum URL, local path); separate direct evidence from analogy or speculation.
- From upstream solutions extract only verifiable, transferable design ideas; do not copy code or assume identical semantics.
- Do not download whole upstream reference repositories. A local OpenVINO download is for reading/editing only and never overwrites an existing target path. Record source, branch and commit.
- If the remote environment report is `BLOCKED`, phase 2 may still do the design, but implementation validation after G4 cannot be released.
- The orchestrator consolidates conflicts, gaps and unverified assumptions; materials that could not be obtained are marked explicitly, and missing material is never treated as negative evidence.

## 2. Phase 2: serial design, review and implementation

### 2.1 Design and implementation plan

After phase 1 finishes and the orchestrator has consolidated the results, call `gpu-plugin-design-planner` to produce `design/design.md`. The design's remote validation plan uses the host, checkout and build targets confirmed in `remote/remote-env-report.md`. The design covers at least: problem/scope, current implementation, constraints and invariants, affected modules/interfaces, alternatives, compatibility and fallback, correctness tests, performance tests, risks and open items. Performance tasks must give a reproducible same-input baseline/A-B plan; new features must give a reference implementation and the basis for numerical tolerances.

### 2.2 Independent design review

Then call `gpu-plugin-design-reviewer` to challenge the design in an independent context: requirement coverage, fit with the current architecture, interface/resource lifetimes, edge cases, numerical correctness, performance assumptions, test coverage, and rollback. It writes `design/design-review.md`; the verdict can only be `PASS`, `PASS WITH CONDITIONS` or `BLOCKED`, with severity, evidence and closure condition for each finding.

When the design does not pass, the orchestrator collects the findings, the design agent revises, and the design is reviewed again; implementation must not start while review findings are open. Every design change must be reflected in the design document.

### 2.3 Implementation

Call `gpu-plugin-implementer` only after the design has passed. The implementation agent must first read the design and the relevant code, then change things along the impact chain kernel → dispatch/host parameters → buffer/lifetime/capability fallback → tests. It first searches for and reuses existing OpenVINO logic, common helpers, neighboring primitives/kernels and test patterns; when no reusable implementation exists, it must cite the closest similar implementation and explain the differences before adding new logic. Naming, formatting and code organization follow the existing conventions of the same OpenVINO directory/module, the in-repo skills/policies (coding style and code review skills under `.claude/skills`/`.agents/skills`, `.github/instructions`, `copilot-instructions.md`) and the applicable C++/OpenCL skills; the implementation report lists the in-repo skills/policies applied. New paths are opt-in by default with a working fallback kept; if the design explicitly changes default behavior, add evidence and a rollback method. Modifying existing OpenCL kernels is allowed, subject to the regression-prevention rules in "Modifying existing OpenCL kernels" below. Production source changes stay in the user-specified checkout; build and validation commands run only on the target remote machine. The report goes to `implementation/implementation-report.md`.

### 2.4 Modifying existing OpenCL kernels

Modifying existing OpenCL kernels (`.cl` sources and their JIT constants and dispatch parameters) is allowed. Design, review and implementation must not treat "do not modify existing kernels" as a default constraint or premise; changing an existing kernel and adding a new kernel/impl are equal candidates to compare. Existing kernels are often shared by several primitives, dtypes, layouts and platforms, so changes must be careful and **must not cause regressions**:

1. **Impact analysis (design phase)**: list every `.cl` file and kernel entry point to be changed, and use source search (kernel name, `#include` relations, kernel_selector/ocl_v2 registration, JIT macros) to find all users: which primitives/impls, which JIT variants (dtype/layout/macro combinations), which platform/device-capability paths. Put the result in the design document.
2. **Isolate the change**: prefer JIT macros, compile-time conditions or a new kernel entry point so that the change is confined to the target path and the kernel code generated for non-target paths stays identical. Never change the math semantics, precision, layout or default behavior of other paths for the target scenario. If shared logic really must change, justify it in the design and widen the regression scope.
3. **Correctness regression**: on the remote machine, run the complete existing unit test set of every primitive that uses the kernel (not only the new tests) before and after the change, covering the affected dtype/layout/edge combinations; compare item by item with the baseline — no new failures are allowed.
4. **Performance regression**: besides the target shapes, pick representative non-target shapes/dtypes on the affected paths and run same-input A/B; no slowdown beyond noise is allowed. Put the results in the performance report.
5. **Handling regressions**: when a regression is found, fix or revert the change; do not offset another path's regression with the target scenario's gain, and do not release it by merely writing the regression into the report.
6. **Reporting**: the implementation, performance and code verification reports list the modified existing kernels, the impact analysis, and the regression test commands and results; the code verification agent independently re-checks this evidence.

## 3. Phase 3: performance optimization and pipeline integration validation

Run against the [acceptance gates](./references/acceptance-gates.md); when prerequisites are not met, mark `BLOCKED`. Theoretical numbers never replace measurements.

1. **Performance optimization**: call `gpu-plugin-performance-optimizer`. On the specified remote machine, establish a same-device, same-input baseline and confirm the GPU/driver and that no old remote processes are running; run GPU benchmarks serially with explicit warmup/iterations/timing boundaries, and report mean/median/high percentiles plus raw samples. Profile with VTune or unitrace and refine bottlenecks with hardware metrics: XMX/XVE utilization, memory (bandwidth/L3/SLM/cache hits) and TLB. Use the roofline as an upper-bound reference, not a guaranteed target; every optimization conclusion has an A/B or is marked unverified. If the remote is unreachable, mark `BLOCKED`; never run it locally instead. Results go to `results/performance-report.md`.
2. **Pipeline integration test**: after the performance task has stopped (confirm it), call `gpu-plugin-pipeline-tester`. On the specified remote machine it runs real models through the GenAI pipeline (preferably `openvino.genai/tools/llm_bench/benchmark.py`) to validate module interplay, accuracy/output quality, stability and end-to-end performance. It then profiles the same command with unitrace or VTune, takes the kernel data of prefill and of the 30th decode step separately, sorts by time and gives the **top-10 kernels** and their shares. Only **kernels above 10% share** are analyzed one by one for optimization headroom (compare with the roofline/bandwidth/compute upper bound and hardware metrics; check whether the kernel is fixed inside a library and whether it can be fused or eliminated). Kernels without headroom get a written reason and are not optimized further; kernels at or below 10% are only recorded. Results go to `results/integration-report.md`.
3. The orchestrator checks whether the targets are met. When a kernel above 10% share has actionable headroom, hand it to the performance optimization agent for kernel-level optimization, then return to the pipeline for re-measurement. For other unmet items, call the implementation/optimization agent only for actionable failures and re-run the affected tests. By default at most 3 rounds; if the target is still not met, report the blocking reason, the evidence and possible next steps — no endless retries and no claims of success.

## 4. Phase 4: code verification and closeout

Call `gpu-plugin-code-verifier` to check design consistency, code structure/naming, OpenVINO style, clang-format/clang-tidy (if available in the environment), static analysis, unit/integration tests, edge cases, diff scope and uncommitted changes. All build, test and formatting/static-analysis commands must run on the specified remote machine; local work may cover source reading and diff review, but local validation results never count as gate evidence. The report goes to `verification/code-verification.md`. Tools that were not run must be marked with the reason; "not run" is never written as "passed".

After the code verification agent completes the G7 code review with a `PASS` verdict, it must create a local git commit on the remote machine and in the remote OpenVINO checkout specified in `remote/remote-env-report.md`; this rule is the explicit commit authorization and needs no second confirmation. First confirm that the remote branch/HEAD matches the report, that a git author/committer identity is configured, and that the index holds no staged content unrelated to the task; stage only files that belong to the task and have been reviewed, re-check the staged diff, commit, and record the remote host alias, checkout, commit hash and committed files. Never push code, branches or tags, and never open a PR. If G7 did not pass, the remote identity is missing, the diff contains user changes that cannot be isolated, or the index holds unrelated content, do not commit: mark G8 `BLOCKED` and record the reason. Never overwrite, reset or clean user changes.

## Safety and evidence rules

- Never put credentials, passwords, tokens, private model weights or unauthorized code into reports or commits. Machine addresses and credentials found in local skills are treated as possibly stale and sensitive and are never copied into new files. Remote access uses the secure authentication the user has already configured.
- Confirm the device is idle before running GPU benchmarks; never run benchmarks in parallel on the same GPU. Interrupting a local SSH session does not stop the remote job; before re-running, confirm on the target machine that the old process has ended.
- Never claim to have run commands/tests that were not executed; never fabricate latency, bandwidth, roofline, accuracy or upstream analysis results.
- Builds and all validation (unit/integration/E2E tests, clang-format/clang-tidy, static analysis, benchmarks) are allowed only on the user-specified remote machine. If the remote machine, access or working path is not configured, unavailable, or source synchronization cannot be trusted, mark `BLOCKED` and report it to the user; no local fallback.
- When editing locally and building remotely, first check the branch, commit and uncommitted state of the remote checkout; sync only the task's files and never overwrite existing remote changes; record the source commit/hash before and after the build and confirm the remote validated exactly this change. Never write authentication details into reports. From phase 2 on, every role uses the host, checkout, build targets and sync method confirmed in `remote/remote-env-report.md`.
- Before adding code, locate reusable OpenVINO logic and similar neighboring implementations; if nothing is reusable, the design/implementation report cites the closest OpenVINO pattern and explains why it cannot be reused directly. Naming, formatting and header/API organization stay consistent with OpenVINO code in the same directory.
- Anything that cannot be reproduced, unsupported target hardware, missing dependencies or permission limits are explicitly labeled as assumption/blocked; the orchestrator handles them by the recommended option and records them, without asking the user.

## Final deliverables

The orchestrator summarizes: request and scope; changed files/modules; design review verdict; correctness and integration test evidence; performance baseline and A/B (including device/shape/protocol); clang/static-analysis results; rollback/compatibility; items not yet verified; reproduction commands; and the remote commit host/checkout/hash/file list (if created after G7 PASS). Use the [validation report template](./templates/validation-report.md) for consistent reporting.

Finally write `report/workflow-report.md` from the [workflow report template](./templates/workflow-report.md), recording each worker agent's work, analysis results, design, implementation, test results and performance optimization (data consistent with the dashboard), then sync the final verdict and report path to the dashboard with `task_state.py final`.

## Memory capture (mandatory at the end of every task)

At the end of every task, lessons and pitfalls must be collected and written into `memory/`, whether the verdict is `PASS`, `PASS WITH CONDITIONS`, `BLOCKED` or the task was aborted (lessons from failures and blockers count too). This step belongs to the G8 closeout gate, in this order: write `report/workflow-report.md` → memory capture and consistency check → write the result into the report's "Memory updates" section → `gate --id G8` → `final`.

1. **Collect**: review the task's pitfalls, failed assumptions, corrections to measurement methods, practices the user corrected, and all candidates from the workers' "Lessons to capture" sections; drop one-off, task-specific details that are not reusable.
2. **Search before writing**: for each candidate run `memory_tool.py search --query <keyword> --tag <tag>` first. When an existing entry covers the same topic, update it in place (edit the entry directly) or `confirm` it; do not add a duplicate.
3. **Write**: add new lessons with `python3 <skill-root>/scripts/memory_tool.py add --category PROC|REM|PERF|GPU|TEST --title ... --tags ... --symptom ... --action ... --source ...` (the script rejects text that looks like credentials/IPs and lists possibly related existing entries to check). Use `confirm --id <ID> --task <task>` when an existing entry was validated again, and `supersede --id <ID> --reason ... [--by <new ID>]` when it was refuted.
4. **Remove contradictions**: run `memory_tool.py check`, fix structural errors (duplicate IDs, missing fields, duplicate titles), and review every "possible conflict" pair it lists. `check` only gives hints based on tags/titles and does not replace manual review: the orchestrator must also read all active entries (every `lessons-*.md`) and confirm that the entries added or changed by this task are consistent with the other entries and with the harness rules. No two active (not superseded) entries may give contradictory conclusions or actions, and the memory must not conflict with harness rules such as SKILL.md, the agent files and acceptance-gates. When a conflict is found, check the evidence and let the side with stronger or newer evidence win: merge into one entry, or `supersede` the wrong one and state what replaces it; if they merely apply under different conditions, write each one's scope into both entries. If a harness rule itself is wrong, fix the rule file as well and say so in the report.
5. **Case summary**: add a task summary at `memory/cases/<date>_<task>.md` (result, paths, reusable conclusions, remaining headroom).
6. **Record**: in the workflow report's "Memory updates" section, list the entry IDs added/updated/confirmed/superseded, the conflicts handled, and a summary of the final `check` output.

Memory entries contain only reusable facts and actions, separate measured/derived/assumption, and never contain credentials, IPs or private paths.

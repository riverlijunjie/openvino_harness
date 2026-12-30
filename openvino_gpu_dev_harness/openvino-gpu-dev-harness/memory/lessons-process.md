# Process and collaboration

### L-PROC-01 All gates must be persisted at closeout
tags: dashboard, gate, closeout
Symptom: After writing the report and calling `final`, G8 was still NOT RUN; the dashboard showed "100% progress but G8 not run", which is self-contradictory.
Action: Use a fixed closeout order: write the workflow report → memory capture and the `memory_tool.py check` consistency check (result recorded in the report's "Memory updates" section) → `gate --id G8 --status PASS --evidence report/workflow-report.md` → `final`. Before every `final`, self-check that no gate in G0–G8 is NOT RUN.
Source: distilled from earlier harness runs

### L-PROC-02 Do not ask; decide with the recommended option
tags: user-interaction, decision
Symptom: The workflow has decision points (scope choices, GO/NO-GO) and users asked mid-run to stop being asked. This is now a global harness rule (SKILL.md "Decision principle").
Action: Never ask during the run; pick the recommended option and continue, and record it truthfully with `event` and in the workflow report's "Automatic decisions (recommended options)" section. Hard constraints (no push, remote-only validation, no credentials) are never relaxed by this. Relaxing a strict requirement from the design on your own must be disclosed together with substitute evidence. Stating "use the recommended options" in the initial task prompt avoids mid-run interruptions.
Source: distilled from earlier harness runs; harness rule (SKILL.md "Decision principle")

### L-PROC-03 Diagnose first; NO-GO is a valid outcome
tags: performance, scope, no-go, diagnosis
Symptom: An initial optimization hypothesis (fusing an extra post-op into a oneDNN primitive to speed up prefill) was refuted by cheap diagnostic experiments: the post-op cost turned out to be inherent inside the library and not removable from the plugin side.
Action: In the design phase, schedule the cheapest diagnostic experiment first and validate the hypothesis with an independent microbenchmark before deciding to implement. Measure the actual cost of library-internal steps (e.g. oneDNN post-ops) before planning fusion work around them. Report a NO-GO honestly instead of forcing an implementation to have something to show; keep the scope to where the gain was actually measured.
Source: distilled from earlier harness runs (measured)

### L-PROC-04 Verify the layout assumed by a standalone kernel first
tags: performance, layout, microbenchmark
Symptom: A standalone microbenchmark assumed a weight scale/zero-point layout of [N][G], but the real layout was a different dtype in `fbyx` [G][N]; the first round of conclusions was void and had to be re-measured.
Action: Before a microbenchmark, dump the layout and dtype of weights, scales and zero-points from the real model/primitive; never rely on design assumptions. Take benchmark inputs from the real model whenever possible.
Source: distilled from earlier harness runs (measured)

### L-PROC-05 Design review takes several rounds
tags: design-review
Symptom: Designs typically needed about three review rounds to reach PASS WITH CONDITIONS; the recurring conditions were a rollback switch, test coverage and a rationale for numeric tolerances.
Action: Put the rollback (env switch), a reproducible A/B plan and the tolerance rationale into the first draft to save a round. Every design change must be synced into design.md, and each version should be kept as a backup.
Source: distilled from earlier harness runs

### L-PROC-06 Dashboard metric conventions
tags: dashboard, metric
Symptom: The same metric with a different `scenario` string per stage was split into several groups; throughput duplicated latency; too many metrics made the page cluttered.
Action: Use exactly the same scenario for a metric across all stages; chart latency only (do not add throughput as a duplicate); record intermediate stages (diagnosis, standalone kernel, implementation, optimization rounds) to form a multi-step trend; improvements are computed from `kind=measured` values only. Do not edit data by rewriting metrics.jsonl directly, except to clean duplicates with a check afterwards.
Source: distilled from earlier harness runs

### L-PROC-07 Dashboard access
tags: dashboard, network
Symptom: The dashboard binds to 127.0.0.1 by default and VS Code Remote-SSH port forwarding failed; curl through a corporate proxy returned 403.
Action: Per SKILL.md, do not expose the dashboard to a shared network with `--allow-remote`. When VS Code auto-forwarding fails, use a manual `ssh -L <local port>:127.0.0.1:<port> <host alias>` and pick an uncommon port; add `--noproxy '*'` to curl tests; the browser may need a proxy exception. `pkill -f dashboard_server.py` also matches your own shell; kill the exact PID instead.
Source: distilled from earlier harness runs

### L-PROC-08 Dashboard CSP
tags: dashboard, frontend
Symptom: The page CSP is `default-src 'self'`, so inline scripts are blocked and `innerHTML` is a risk.
Action: Render the frontend with DOM APIs only (including the markdown renderer); `setAttribute("open", null)` produces `open="null"`, so use conditional attributes. For screenshot checks use `chrome --headless=old --virtual-time-budget=15000` with a large enough `--window-size`.
Source: assets/dashboard/dashboard.js

### L-PROC-09 Token usage records
tags: tokens, dashboard
Symptom: `tokens --agent` only accepts the whitelisted agent names.
Action: Use the names from the role matrix; when usage is not available, estimate from character counts and label it `estimated`.
Source: scripts/task_state.py

### L-PROC-10 Every agent scans skills and reports lessons
tags: skill, memory, evolution, handoff
Symptom: Worker agents that did not check skills/memory repeated known pitfalls; agents without an execute tool cannot run the scan script.
Action: The orchestrator scans before delegating and puts the hit paths and memory IDs into the handoff; worker reports contain the `## Skills/memory consulted` and `## Lessons to capture` sections; at closeout the orchestrator reviews them and runs memory_tool add/confirm/supersede.
Source: harness rule update; distilled from earlier harness runs

### L-PROC-11 Modifying existing OpenCL kernels is allowed, but needs impact analysis and regression testing
tags: kernel, opencl, design, regression
Symptom: A design added its own constraint "do not modify any OpenCL/CM compute kernel source (.cl)", which excluded a potentially better option of changing an existing kernel; at the same time, existing kernels are often shared by several primitives/dtypes/layouts/platforms, so careless changes easily cause regressions.
Action: Do not treat "do not modify existing kernels" as a default constraint; compare it on equal terms with adding a new kernel/impl. When changing an existing .cl, follow SKILL.md §2.4 (Modifying existing OpenCL kernels): the design lists all users (primitive/JIT variant/dtype/layout/platform), the change is isolated with JIT macros or a new entry point where possible, the full existing unit test set of every related primitive runs remotely before and after the change, non-target shapes get a performance A/B, and any regression is fixed or the change is reverted.
Source: harness rule (SKILL.md §2.4); distilled from earlier harness runs

### L-PROC-12 Handling failed worker agent model calls
tags: subagent, model, retry, review, timeout
Symptom: A reviewer model reviewing a whole design hit repeated HTTP/2 stream timeouts (300 s) with no output; a small/low-tier model refused a long delegation prompt; a mid-tier model occasionally stopped responding and left only the template. A low-tier model twice acted as if it were the orchestrator (wrote status/ledger files, claimed a token limit and paused, did not fetch the paper).
Action: After a failure first check whether the output file was written; split reviews by item (e.g. one call per priority group) to shorten each streaming call; retry low-tier models with a short, specific prompt; record retry counts and reasons in a dashboard event and the token note; do not change the tier assignment because of a single failure. The first sentence of a worker prompt must say "You are not the orchestrator; write only the specified files". Two consecutive invalid outputs follow the timeout downgrade rule and switch to the fallback model (which has produced acceptable results in such cases). A re-review that only checks the closure table avoids long streaming timeouts.
Source: distilled from earlier harness runs (dashboard events)

### L-PROC-13 Dashboard metric direction, source grouping and A/B control arms
tags: dashboard, metric, memory
Symptom: Memory-size and ms/token metrics were once marked better=higher; metrics with the same name but different measurement sources (plugin vs driver vs llm_bench) were merged into one line, and same-binary OFF control arms interleaved with optimization stages, so the chart showed fake regressions that contradicted the same-scope A/B conclusion in the report.
Action: `task_state.py` now defaults to `lower` for time and memory units (including ms/token), and the dashboard groups by source and excludes stages ending in `-off` from trends and comparisons. Keep using these conventions: keep the same `source` and `scenario` for a metric across all stages, and always name same-binary control arms `<stage>-off`. When correcting old data, back it up first and verify line counts afterwards.
Source: scripts/task_state.py, assets/dashboard/dashboard.js; distilled from earlier harness runs

### L-PROC-14 Worker agents can overwrite environment variables in a shared terminal
tags: subagent, terminal, env, dashboard
Symptom: Variables exported by the orchestrator (e.g. the task_state.py path and workspace) were overwritten or cleared by a worker agent in the same terminal; later task_state.py commands failed with Permission denied or a missing --workspace, and token/gate records were silently lost.
Action: Define absolute-path variables inline in each orchestrator command (e.g. `WS=...; T="python3 .../task_state.py"`) instead of relying on exports across calls; tell worker agents in the delegation prompt not to change those variables; verify writes with `show`.
Source: distilled from earlier harness runs

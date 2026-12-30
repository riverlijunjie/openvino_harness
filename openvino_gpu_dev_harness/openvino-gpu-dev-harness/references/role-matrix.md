# Role and Phase Matrix

## Model families and tiers

Models are configured as "family × tier (High-1/High-2/Medium/Low)". The single source of truth is [model-profiles.json](./model-profiles.json); the tables below mirror it, so update them when you edit the file. The user picks the family in the task request; if none is picked, the default family (Gemini) is used. The High-2 tier is reserved for the design review: in the Claude family it is a Gemini model, so the reviewer and the design author come from different models and the review stays independent. Model names are only preferences and are not written into agent frontmatter; if the runtime does not offer a model, choose the closest model of the same tier and record the model actually used with `tokens --model`.

| Family | High-1 (`high1`) | High-2 (`high2`) | Medium (`medium`) | Low (`low`) |
|---|---|---|---|---|
| `claude` (Claude Code family) | claude opus 5.5 high | gemini 4 carbon high | claude sonnet 5.5 high | claude haiku 5.5 high |
| `gemini` (default) | gemini 4 carbon medium | gemini 4 carbon medium | gemini 4 neon medium | gemini 4 hydrogen medium |

### Model timeout downgrade (fallback model)

The fallback model is `gpt-6.2 sol` (`fallback_model`/`fallback_policy` in `model-profiles.json`) and applies to the orchestrator and all worker agents:
- When a call to a model times out, retry the same model once; 2 consecutive timeouts count as a persistent timeout, and the current task immediately continues on the fallback model without asking the user.
- The downgrade is per model: for the rest of the task the persistently timing-out model is replaced by the fallback model (every agent that uses it goes straight to the fallback model on its next delegation); models that did not time out are unaffected. The original model may be probed with one call once per phase (or whenever the orchestrator believes the service has recovered) and is restored if the probe succeeds.
- After a downgrade, the design review must still use a different model than the design author: if the fallback model equals the author's model, use another available model of the same tier first, then the fallback model, and explain the choice in the report.
- If the fallback model also times out persistently, that agent is marked `BLOCKED`.
- Every downgrade/restore is written with `task_state.py event` (original model, fallback model, timeout count, affected agents), the model that actually served is recorded with `tokens --model`, and it is listed under "Automatic decisions" in the workflow report. A downgrade never relaxes any hard constraint or gate.

`high` is a compatibility alias of `high1`. To choose and inspect: `init_task.py --model-family claude|gemini [--model-override AGENT=TIER|FAMILY:TIER]`; for an existing task use `task_state.py models --workspace W --family ...`; `task_state.py models --list` shows everything. The result is written to `model-assignment.md`, the dashboard task info and each agent card. `--model-override` can change the tier of a single agent or cross families (e.g. `gpu-plugin-pipeline-tester=high1`, `gpu-plugin-design-reviewer=claude:high1`).

| Phase | Role / agent | Scheduling | Tier | Main output | May modify OpenVINO source |
|---|---|---|---|---|---|
| Orchestrator | `openvino-gpu-plugin-orchestrator` | Whole workflow | High-1 | `status.md`, final summary | Coordinates; never bypasses gates |
| 1 | Materials research / `gpu-plugin-materials-researcher` | Parallel | Low | `research/materials.md` | No |
| 1 | Industry analysis / `gpu-plugin-industry-analyst` | Parallel | Medium | `research/industry-implementations.md` | No |
| 1 | Local code reading and analysis / `openvino-gpu-code-analyst` | Parallel | Medium | `analysis/openvino-code-analysis.md` | No (may clone a local checkout; no builds) |
| 1 | Remote test environment / `gpu-plugin-remote-env-preparer` | Parallel | Medium | `remote/remote-env-report.md` | No (only prepares the remote checkout and build environment) |
| 2 | Design and implementation plan / `gpu-plugin-design-planner` | Serial, 1st | High-1 | `design/design.md` | No |
| 2 | Design review / `gpu-plugin-design-reviewer` | Serial, 2nd, independent context | High-2 | `design/design-review.md` | No (writes only the review report) |
| 2 | Implementation / `gpu-plugin-implementer` | Serial, 3rd, after design approval | High-1 | `implementation/implementation-report.md` | Yes, only per the approved design |
| 3 | Performance optimization / `gpu-plugin-performance-optimizer` | After correctness | High-1 | `results/performance-report.md` | When the design constraints allow |
| 3 | Pipeline integration test / `gpu-plugin-pipeline-tester` | After the performance task ends, GPU work serial | Medium | `results/integration-report.md` | Only tests/fixes within the approved scope |
| 4 | Code verification / `gpu-plugin-code-verifier` | Last | Medium | `verification/code-verification.md` | Only small, necessary, recorded fixes |

## Dependencies

```text
Materials research ─┐
Industry analysis  ─┤
Code analysis      ─┼─ finish in parallel → orchestrator synthesis → design → independent review → implementation → correctness baseline
Remote environment ─┘                                                                                    ↓
                                                                  performance optimization → pipeline integration test
                                                                          └──── iterate on evidence when failing ────┘
                                                                                               ↓
                                                                                     code verification → closeout
```

### Agent output conventions
Every report should include: task scope; what was read/run; conclusions with evidence labels; references (local absolute/relative paths, line numbers, URLs, commits, commands, devices); what was not covered; risks/open questions; the recommended next action for the next role. Worker agents write only their assigned task workspace report; apart from implementation, authorized optimization and verification fixes, they do not change production source.

Dashboard update responsibilities: the orchestrator records agent status, gates, optimization rounds, per-agent token usage, events and the final result; the performance optimization and pipeline test agents write metrics and top kernels directly as they produce data; other worker agents may report important progress or blockers with `task_state.py event`.

### Workflow-wide hard constraints

- Builds and all executable validation run on the remote machine designated by the orchestrator; without a remote machine the work is blocked, and no local fallback is allowed.
- New logic first looks for and reuses existing OpenVINO code; when nothing is reusable, cite a similar implementation. Naming and style follow the neighboring code in the target directory.
- Pushing code, branches or tags to any remote repository is forbidden.
- After G7 code verification passes, `gpu-plugin-code-verifier` creates the commit in the remote checkout; it is the only role responsible for committing, and the orchestrator verifies and records the commit hash. Never push.
- Implementation and code verification apply the in-repo skills/policies of OpenVINO/GenAI (`.agents`, `.claude`, `.github`).
- Performance profiling uses VTune or unitrace; pipeline tests prefer llm_bench `benchmark.py` and report the top10 kernels for prefill and decode #30 (kernels with >10% share are analyzed one by one for optimization headroom; kernels without headroom are not optimized further).
- Modifying existing OpenCL kernels is allowed but must be done carefully and must not cause regressions: impact analysis + the full existing unit test set of the related primitives + non-target shape performance A/B (SKILL.md §2.4 (Modifying existing OpenCL kernels)).
- At the end of every task (including BLOCKED/aborted) the orchestrator writes the lessons learned to memory and uses `memory_tool.py check` plus a manual read-through to ensure no contradictions between entries, or between entries and the harness rules.

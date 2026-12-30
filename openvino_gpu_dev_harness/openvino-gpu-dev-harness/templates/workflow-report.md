# Workflow Report

- Task:
- Orchestrator/date:
- OpenVINO / OpenVINO GenAI commit:
- Remote validation machine:
- Final verdict: PASS / PASS WITH CONDITIONS / BLOCKED
- Dashboard data: `dashboard/state.json`, `dashboard/metrics.jsonl`

## 1. Requirement and scope

## 2. Gate overview

| Gate | Status | Evidence/report | Notes |
|---|---|---|---|

## 3. Worker agent log

| Agent | Runs | Work done | Main conclusions | Output report |
|---|---:|---|---|---|

## 4. Analysis results (materials, industry approaches, local code gaps, remote environment)

## 5. Design and review verdict

## 6. Implementation (changed files, reused logic, in-repo skills/policies applied)

## 7. Test results (unit/integration/pipeline, remote commands and logs)

## 8. Performance optimization

| Metric | Baseline | Final | Change | Type (measured/derived/estimated) | Source |
|---|---:|---:|---:|---|---|

### Top10 kernels (prefill / decode #30, before and after optimization; kernels with >10% share must have an optimization headroom verdict)

| Stage | Run label | kernel | Share | Optimization applied |
|---|---|---|---:|---|

## 9. Code verification and remote commit (not pushed)

- G7 code review verdict:
- Remote host alias / checkout / branch:
- Committed files:
- Commit hash:
- Remote `git status --short` after commit:
- Push: NO
- If not committed, the blocking reason:

## 10. Token usage

| Agent | Model | Calls | Input | Output | Cached | Total | Type (reported/estimated) |
|---|---|---:|---:|---:|---:|---:|---|

- Total / budget:

## 11. Unvalidated items, risks and follow-up recommendations

## 12. Automatic decisions (recommended options, not confirmed by the user)

| Decision point | Options | Choice | Rationale/evidence | Impact |
|---|---|---|---|---|

## 13. Memory updates (must be completed before G8)

| Operation | Entry ID | Summary / rationale |
|---|---|---|
| add / in-place update / confirm / supersede / merge | | |

- Case summary: `memory/cases/<date>_<task>.md`
- Conflicts/duplicates resolved (entry pair, basis for the decision, resolution):
- Final `memory_tool.py check` output summary (error count, suspected conflicts reviewed pair by pair):

## Skills/memory consulted

- Search commands/keywords:
- Skills/agents/policies used (path, purpose):
- Not used and why:
- Memory entry IDs hit:

## Lessons to capture

- (Good practices / pitfalls hit / assumptions refuted; give the evidence source and label; write "None" if there are none)

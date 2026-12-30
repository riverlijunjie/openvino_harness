# Validation Report

- Agent/date:
- OpenVINO commit:
- Designated remote execution machine/OS/GPU/toolchain:
- Remote checkout/commit/source hash:
- Verdict: PASS / PASS WITH CONDITIONS / BLOCKED

## Environment and inputs

## Test results

| Test category | Remote command/case | Remote device/environment | Status (PASS/FAIL/NOT RUN) | Result/remote log path |
|---|---|---|---|---|

## Correctness/accuracy/stability

## Pipeline end-to-end performance (if applicable)

- Pipeline/command (prefer `openvino.genai/tools/llm_bench/benchmark.py`):
- Model/precision/input token count/generated token count:
- First token / second+ token latency / throughput:

### Kernel share (unitrace / VTune)

- Tool and version, collection command:
- How prefill and decode #30 were split:

(list up to 10 kernels per stage)

| Stage | Rank | kernel | Calls | Total time (ms) | Stage share | Optimization headroom analysis |
|---|---:|---|---:|---:|---:|---|
| prefill | 1 | | | | | |
| prefill | 2 | | | | | |
| prefill | 3 | | | | | |
| decode #30 | 1 | | | | | |
| decode #30 | 2 | | | | | |
| decode #30 | 3 | | | | | |

## Static analysis/format/code review (verification agent fills this in)

- In-repo skills/policies checked against:

## Design consistency and Git diff scope

- Existing logic/helpers reused:
- Similar implementation used when nothing was reusable, and differences:
- OpenVINO naming/style reference locations:

## Failures, blockers, unvalidated items and reproduction steps

## Final verdict and remote commit (performed after G7 PASS)

- Code review verdict/G7:
- Remote host alias and checkout:
- Branch/HEAD before commit:
- Committed files (only this task's reviewed files):
- Commit hash:
- `git status --short` after commit:
- Push: NO (forbidden)
- Reason for not committing (if G7 is not PASS or the safety conditions are not met):

## Skills/memory consulted

- Search commands/keywords:
- Skills/agents/policies used (path, purpose):
- Not used and why:
- Memory entry IDs hit:

## Lessons to capture

- (Good practices / pitfalls hit / assumptions refuted; give the evidence source and label; write "None" if there are none)

# Task Request

## User requirement

<!-- The behavior the user wants to change, verbatim or as an accurate summary -->

## Model family

- Model family (`claude` | `gemini`, default `gemini`):
- Per-agent tier/family overrides (optional; tiers are `high1`/`high2`/`medium`/`low`, e.g. `gpu-plugin-pipeline-tester=high1`):

## OpenVINO repositories

- Upstream URLs: `https://github.com/openvinotoolkit/openvino.git`, `https://github.com/openvinotoolkit/openvino.genai.git`
- Local paths (openvino / openvino.genai):
- Branch/commit:
- Pre-existing changes in the working tree:

## Target environment

- Designated remote machine/OS/toolchain:
- Remote OpenVINO / GenAI checkout/branch/commit/working path:
- Remote access method (configuration name/alias only; never a password/token):
- Is the local edit path the same as the remote validation path:
- Performance tools (VTune / unitrace):
- OS/compiler/build configuration:
- GPU/driver/device:
- Model/weight version (do not copy weights or private paths):
- Pipeline test parameters (llm_bench input token count, generated token count ≥ 31, precision):

## Acceptance criteria

- Functionality/correctness:
- Performance (if applicable):
- Integration/end-to-end:
- Code quality:

## Scope and constraints

- Allowed changes:
- Non-goals:
- Must not touch / must preserve:
- Commit rule (fixed): after the G7 code review is PASS, create a commit in the designated remote checkout containing only this task's reviewed files, do not push; this rule is the commit authorization
- Pushing to any remote repository is forbidden: yes (fixed)
- Builds, tests, format/static analysis and performance validation all run remotely: yes (fixed)
- Prefer reusing existing OpenVINO logic; reference a similar implementation when nothing is reusable: yes (fixed)
- Naming and code style match the OpenVINO target directory and in-repo skills/policies: yes (fixed)

## Recommended defaults for missing information (do not ask the user)

| Missing item | Recommended value adopted | Rationale | Label |
|---|---|---|---|
| | | | assumption |

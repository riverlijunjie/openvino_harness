# Remote machines, builds and environment

### L-REM-01 Build parallelism
tags: build, gcc
Symptom: A very high `-j` value triggered a gcc internal compiler error (ICE), typically from memory pressure.
Action: Lower the parallelism to fit the machine's cores and RAM (leave headroom rather than using every core); do per-component installs only, never a full install that overwrites an existing prefix.
Source: distilled from earlier harness runs (remote environment reports)

### L-REM-02 Keep separate baseline and patched installs
tags: build, A/B
Symptom: A/B comparisons need two sets of binaries side by side on the same machine.
Action: On the remote machine keep a baseline install (backup) and a patched install per feature, switched with an env script; record the commit/hash before and after each build; implement feature switches as env variables so the same binary can be compared ON/OFF.
Source: distilled from earlier harness runs (remote environment reports)

### L-REM-03 Local worktree + remote build
tags: git, worktree, user-workspace
Symptom: The user's own OpenVINO checkout had uncommitted changes.
Action: Create a detached worktree under the task workspace `source/openvino` (record the base commit), edit only locally, and sync only this task's files to the remote machine; never reset/clean/overwrite the user's checkout. Local commits are never pushed.
Source: distilled from earlier harness runs

### L-REM-04 Pre-existing crashes must be proven on the baseline
tags: CM, clang, tests, known-issue
Symptom: Some tests crash independently of the change, e.g. CM tests inside the clang FE wrapper when the CM frontend is not configured.
Action: Configure what the environment requires (e.g. `CM_FE_DIR` for CM tests); if the crash persists, prove it reproduces on the unmodified baseline and list it in the report as a known exclusion with that evidence; never ignore it silently.
Source: distilled from earlier harness runs (code verification reports)

### L-REM-05 Shared remote machines
tags: environment, disk, shared-machine
Symptom: Remote machines are often shared: disks were nearly full and other users' directories lived next to the task workspace.
Action: Work only inside the task's assigned remote workspace; check free disk space at the start and keep build directories small; never touch other users' directories.
Source: distilled from earlier harness runs (remote environment reports)

### L-REM-06 Credentials
tags: security
Action: Prefer key-based SSH through a configured host alias; any host names/passwords given in a task request are used only to log in and are never written into reports, the dashboard, skills or memory; credentials found in old local skills are treated as sensitive and never copied.
Source: harness security rule (SKILL.md "Safety and evidence rules")

### L-REM-07 Running clang-tidy from a GCC build directory: compdb cleanup and a pinned ninja
tags: clang-tidy, compdb, PCH, ninja, OpenCL, plugins.xml
Symptom: Without CMAKE_EXPORT_COMPILE_COMMANDS there is no compilation database; running clang-tidy with GCC build flags fails on missing headers because it cannot parse GCC's precompiled header cmake_pch.hxx. Mixing the system ninja and a venv ninja of a different version changes the .ninja_log format and triggers a full rebuild of thousands of targets.
Action: Export a compilation database with `ninja -C build -t compdb`, strip `-include ...cmake_pch.hxx` and GCC-only `-Wno-*` flags with a regex, then run clang-tidy. Remote scripts always use the same absolute ninja path, including queries such as `ninja -n` (a dry run with a different ninja also rewrites .ninja_log, see L-REM-08). OpenVINO loads the GPU plugin through plugins.xml next to libopenvino.so, so ABBA tests must install into the matching runtime directory and confirm with telemetry counters that the intended build is active.
Source: distilled from earlier harness runs (code verification and performance reports)

### L-REM-08 New OpenVINO prefix and GenAI/pyopenvino version coupling
tags: build, genai, pyopenvino, install, setupvars
Symptom: Rebuilding only the GPU plugin at a new commit made the _pyopenvino version check fail, and LLMPipeline dlopen'ed an old CPU plugin with undefined symbols. `source setupvars.sh` swallows the script's positional arguments; a `bash -c 'set --; source ...'` form cleared the forwarded arguments while the outer script still printed rc=0.
Action: Create the new prefix with `cp -a` from the old one and install over it: rebuild pyopenvino and every plugin/frontend in the prefix at the same commit (GenAI itself need not be rebuilt). In scripts do `args=("$@"); set --` before `source`, then use `"${args[@]}"`; check the rc in the child process's result JSON rather than an echo. All queries (including `ninja -n`) use the same absolute venv ninja path (complements L-REM-07).
Source: distilled from earlier harness runs (remote environment and performance reports)

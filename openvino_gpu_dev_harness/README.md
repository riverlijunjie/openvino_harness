# OpenVINO GPU Plugin Development Harness

A reusable multi-agent harness for VS Code / GitHub Copilot custom agents that drives OpenVINO GPU plugin work (features, bug fixes, kernels/primitives, performance optimization) through four phases and eleven roles: parallel research, serial design → independent review → implementation, roofline-driven optimization with pipeline integration testing, and final code verification. `SKILL.md` defines the workflow and the global hard constraints; the harness adds callable agents, phase gates, report templates, a task-workspace initializer, a live dashboard and a self-growing memory.

The harness ships without any task history: `memory/cases/` is empty and the lessons in `memory/lessons-*.md` are generic. Each deployment grows its own memory from its own tasks.

## Contents

| Path | Purpose |
|---|---|
| `install.sh` | Installs the skill and agents into a repository (default `<repo>/.github`). |
| `task_template.txt` | Template for a task request to paste into chat (placeholders only, no credentials). |
| `agents/*.agent.md` | 1 orchestrator and 10 single-responsibility worker agents (phase 1 has 4 parallel workers: materials research, industry analysis, local code analysis, remote test environment). |
| `openvino-gpu-dev-harness/SKILL.md` | The installable multi-phase workflow skill. |
| `openvino-gpu-dev-harness/references/` | Role/phase matrix, acceptance gates, local skill map, model profiles. |
| `openvino-gpu-dev-harness/templates/` | Templates for the request, research, design, review, validation, evidence ledger and workflow reports. |
| `openvino-gpu-dev-harness/scripts/init_task.py` | Creates an isolated workspace for one task; never clones repositories, changes OpenVINO source or overwrites existing directories. |
| `openvino-gpu-dev-harness/scripts/discover_local_skills.py` | Searches the configured local skill roots, the harness itself, user-level locations and in-repo skills/policies. |
| `openvino-gpu-dev-harness/scripts/task_state.py`, `dashboard_server.py`, `assets/dashboard/` | Records workflow state and metrics and serves the live web dashboard. |
| `openvino-gpu-dev-harness/references/skills/` | Generic skill library shipped with the harness (`<category>/<skill>/`, catalog in its `README.md`); git-ignored, see below. |
| `openvino-gpu-dev-harness/scripts/usage_ingest.py` | Optional: imports exact token usage and cost from Claude Code session transcripts into the dashboard. |
| `openvino-gpu-dev-harness/scripts/memory_tool.py`, `memory/` | Cross-task lessons learned: search, add, confirm, supersede, consistency check. |

## Requirements

- Python ≥ 3.8 (standard library only) on the machine that runs the agents.
- VS Code with GitHub Copilot custom agents/skills support (or another runtime that reads `.github/agents` and `.github/skills`).
- A remote build/test machine with an Intel GPU, reachable by key-based SSH (an alias in `~/.ssh/config`). All builds and validation run there; the harness never builds or tests locally.
- On the remote machine: the OpenVINO build toolchain, and ideally unitrace and/or VTune, plus the Python dependencies of `openvino.genai/tools/llm_bench`. The remote-environment agent checks and reports what is available.

## Harness skill library

`openvino-gpu-dev-harness/references/skills/` is a library of generic skills that ships with the harness, organized as `<category>/<skill>/` (kernel, gemm, attention, moe, gguf, runtime, profiling, debug, testing, build-env, code-quality, design, process). It needs no other skill repository: skills link to each other inside the library, scripts find sibling skills under `<SKILLS_DIR>/<category>/<skill>`, and machine-specific values are placeholders or environment variables. Discovery lists it as the `harness-skills` source; the [catalog](openvino-gpu-dev-harness/references/skills/README.md) describes every skill. To add or remove a skill, add or delete its directory and its catalog row.

The library is **git-ignored on purpose** because parts of it originate from internal repositories, so a plain `git clone` does not carry it. Ship it with the harness directory instead, for example:

```bash
tar czf openvino_gpu_dev_harness.tgz --exclude=__pycache__ -C <parent-dir> openvino_gpu_dev_harness
# on the new machine: tar xzf openvino_gpu_dev_harness.tgz && openvino_gpu_dev_harness/install.sh --git-exclude <openvino>
```

## Install

From this directory:

```bash
./install.sh <path-to-openvino-checkout>                  # -> <openvino>/.github/{skills,agents}
./install.sh --git-exclude <path-to-openvino-checkout>    # also hide the files from 'git status'
./install.sh --prefix <dir>                               # any other customization directory
./install.sh --force <path-to-openvino-checkout>          # upgrade; keeps the installed memory/
```

`--git-exclude` is recommended: it adds the installed paths to `.git/info/exclude`, so the harness never shows up as untracked files in the OpenVINO checkout and cannot be staged by accident. The memory lives inside the installed skill directory (`.github/skills/openvino-gpu-dev-harness/memory/`); `--force` keeps it unless `--reset-memory` is also given. Back it up or keep it in version control if you want to share lessons across machines.

Manual install is equivalent:

```bash
mkdir -p .github/agents .github/skills
cp -R <harness>/openvino-gpu-dev-harness .github/skills/
cp <harness>/agents/*.agent.md .github/agents/
```

After installing, pick `openvino-gpu-plugin-orchestrator` in chat or run `/openvino-gpu-dev-harness`. If your runtime uses different search paths for custom agents/skills, install there with `--prefix`. Worker agents are hidden from the picker (`user-invocable: false`); the orchestrator calls them phase by phase.

## Configure

| Setting | How |
|---|---|
| Local skill roots | `export OV_HARNESS_SKILL_ROOTS=/path/a:/path/b` (`os.pathsep`-separated; replaces the defaults). Defaults, skipped when absent: `~/workspace/frameworks.ai.openvino.llm.prc-skills`, `~/workspace/openvino-gpu-plugin-skills`, `~/workspace/openvino.skills`. Add extra roots per call with `--root`. |
| Workspace scanned by `--scan-workspace` | `export OV_HARNESS_WORKSPACE=<dir>` (default `~/workspace`). |
| Model family / tiers | `openvino-gpu-dev-harness/references/model-profiles.json` (single source of truth for families, tiers, role tiers and the fallback model). Choose per task with `init_task.py --model-family claude\|gemini` or in the request. |
| Remote machine | Per task, in the request (see `task_template.txt`): SSH alias, remote workspace, checkouts, build command, GPU peak numbers for the roofline. Never put passwords or tokens in the request or any file. |

Check what discovery finds on a new machine:

```bash
python3 .github/skills/openvino-gpu-dev-harness/scripts/discover_local_skills.py --kind skill --query kernel --limit 5 --describe
```

## Run a task

1. Fill in `task_template.txt` and paste it into chat with the orchestrator agent selected.
2. The orchestrator creates the task workspace (or you do it yourself) in a persistent directory outside the OpenVINO source tree:

   ```bash
   python3 .github/skills/openvino-gpu-dev-harness/scripts/init_task.py \
     --work-root <work-root> --slug <task-slug> [--model-family claude|gemini]
   ```

   This creates `<work-root>/<YYYY-MM-DD>_<task-slug>/` with `research/`, `analysis/`, `remote/`, `source/openvino/`, `skills/`, `tests/`, `logs/`, `results/`, `design/`, `implementation/`, `verification/`, `report/` and `dashboard/`, plus the initial reports. `source/openvino/README.md` only records which checkout is used; the script never copies or downloads OpenVINO.

## Live dashboard

Start the read-only page (listens on `127.0.0.1:8765` by default; use VS Code or SSH port forwarding when working remotely):

```bash
python3 .github/skills/openvino-gpu-dev-harness/scripts/dashboard_server.py --workspace <task-workspace>
```

The page refreshes every few seconds and shows overall progress (G0–G8 gates, agent status and elapsed time, optimization round, blockers), model token usage (totals, per agent/model, cumulative curve, optional budget), improvement over baseline per stage, the top kernels of prefill and the 30th decode step, the final result and the event log. Agents write the data through `scripts/task_state.py` (`task`/`gate`/`agent`/`metric`/`kernels`/`tokens`/`event`/`final`) into `dashboard/state.json`, `dashboard/metrics.jsonl` and `dashboard/usage.jsonl`; see `task_state.py --help` and `SKILL.md`. Every metric is labeled `measured`/`derived`/`estimated`, and trends and changes relative to the baseline use measured values only.

## Key rules

- **All builds and validation run on the remote machine specified by the user**, including unit/integration tests, formatting/static analysis and benchmarks. If the remote environment is unavailable, the affected gates are marked blocked; nothing is run locally instead.
- Reuse existing OpenVINO logic/helpers and neighboring implementations first; when nothing is reusable, follow the most similar implementation and record the differences. New code matches the naming and style of the existing OpenVINO code in the target directory.
- After the G7 code review passes, a local commit is created in the remote checkout named in `remote/remote-env-report.md` (authorized by this rule, no second confirmation); only the task's reviewed files are staged. Code, branches or tags are never pushed and no PR is opened; user changes are never overwritten, and there is no automatic checkout/reset/clean and no hardcoded credentials.
- Models are configured as "family (claude / gemini, default gemini) × tier (High-1 / High-2 / Medium / Low)" in `references/model-profiles.json`; the design reviewer uses High-2 (a Gemini model in the Claude family, to keep the review independent). Model names are preferences and are not written into the agent frontmatter; when a model is not available, the closest model of the same tier is used. Two consecutive timeouts of a model (including one retry) switch to the fallback model (`fallback_model`, default GPT-6.2 sol).
- Research/analysis may run in parallel; design, design review and implementation are strictly serial. GPU performance tests and integration tests never run in parallel on the same device.
- Every conclusion separates source facts, derivations, test facts, measurements and assumptions; test or performance data is never fabricated.
- No local skill is hardcoded: `references/local-skill-map.md` only describes where and how to scan. Every task inventories the skills that actually exist on the machine at runtime (the harness skill library plus any local skill repositories) and reads the ones that apply; finding nothing beyond the library is normal on a fresh machine.
- Repositories: `https://github.com/openvinotoolkit/openvino.git` and `https://github.com/openvinotoolkit/openvino.genai.git`. Implementation must apply the skills/policies built into both repositories (`.agents`, `.claude`, `.github`); list them with `discover_local_skills.py --repo <checkout>`.
- Profiling uses VTune or unitrace and analyzes XMX/XVE/memory/TLB. Pipeline tests prefer `openvino.genai/tools/llm_bench/benchmark.py` and use unitrace/VTune to find the top-10 kernels of prefill and the 30th decode step; only kernels above 10% share are analyzed for headroom (kernels without headroom are not optimized further).
- Modifying existing OpenCL kernels is allowed but must be careful and regression-free: the design lists every user, the change is isolated to the target path, and the remote runs the full existing unit test set of the related primitives plus performance A/B on non-target shapes (see `SKILL.md` §2.4).
- **Memory**: `openvino-gpu-dev-harness/memory/` keeps cross-task lessons (process, remote, performance measurement, GPU plugin, testing) and task case summaries. Consult it at the start with `scripts/memory_tool.py search --query <keyword>`; at the end of every task, collect the lessons, write them with `memory_tool.py add`/`confirm`/`supersede`, then run `memory_tool.py check` and read the entries to make sure none contradict each other. Never write credentials or IPs into memory.
- **Local skill/agent search**: `discover_local_skills.py` supports relevance ranking (`--limit`, `--describe`), `--memory` (also search the memory), `--scan-workspace` (scan every project under `OV_HARNESS_WORKSPACE`) and `--json`, and covers the harness's own agents plus user-level locations such as `~/.claude` and `~/.copilot`.

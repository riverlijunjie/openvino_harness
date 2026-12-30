# Local Skill Discovery

This file deliberately lists **no specific skills**. The harness ships its own generic [skill library](./skills/README.md) (see "Harness skill library" below); beyond that, which skills, agents and policies exist depends on the machine: a fresh deployment may have only the library and the skills inside the OpenVINO/GenAI checkouts, while a developer machine may have several more skill repositories. Every task therefore discovers them **at runtime** with `scripts/discover_local_skills.py`; the scan result, not this document, decides what is used. Finding no skill is a normal outcome and never blocks a gate.

## Where the scan looks

| Source | Location | Notes |
|---|---|---|
| Configured skill roots | `OV_HARNESS_SKILL_ROOTS` (paths separated by `os.pathsep`: `:` on Linux/macOS, `;` on Windows). When unset: `frameworks.ai.openvino.llm.prc-skills`, `openvino-gpu-plugin-skills` and `openvino.skills` under `OV_HARNESS_WORKSPACE` (default `~/workspace`) | Every root is optional; a missing one is reported as `NOT FOUND` and skipped. |
| The harness itself | Its skill directory and its agents directory (source layout `<harness>/agents`, or installed layout `<repo>/.github/agents`) | Always present. |
| Harness skill library | `references/skills/<category>/<skill>/` of this skill (label `harness-skills`) | Generic skills shipped with the harness; no other repository needed. See "Harness skill library". |
| User-level locations | `~/.claude/{skills,agents,plugins}`, `~/.agents`, `~/.copilot` | Searched when present; `--no-user` skips them. |
| Target checkouts | `--repo <checkout>`: `.claude/skills`, `.agents/skills`, `.github/{skills,agents,instructions,prompts}`, `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md` | Run it on the OpenVINO and OpenVINO GenAI checkouts; directories that are the same through a symlink are listed once. |
| Extra roots | `--root <dir>` (repeatable); `--scan-workspace` adds every project directory under `OV_HARNESS_WORKSPACE` | Use when the configured roots find nothing relevant. |

The script classifies `SKILL.md` (skill), `*.agent.md` (agent), `*.instructions.md` (instruction), `*.prompt.md` (prompt) and the repository policy files above (policy). It skips `.git`, build/virtualenv directories, task workspaces created by `init_task.py` and the harness skill library inside other roots (it is scanned only as the `harness-skills` source), and never copies or modifies what it finds. A file reachable from several roots is shown once.

## Discovery procedure (every task)

`S=<skill-root>/scripts/discover_local_skills.py`

1. **Inventory (orchestrator, phase 0)**: list everything this machine has, without a query, and keep the result in the task workspace:

   ```bash
   python3 $S --describe --json > skills/discovery.json
   ```

   Once the OpenVINO/GenAI checkouts are known (code analysis and remote environment reports), add the in-repo skills and policies:

   ```bash
   python3 $S --repo <openvino checkout> --repo <openvino.genai checkout> --describe --json > skills/discovery-repos.json
   ```

   Summarize in `skills/selected-skills.md` which roots were found or `NOT FOUND` (the `harness-skills` library is always found when the harness is installed with it) and how many skills/agents/policies each holds.
2. **Per-phase search (before every delegation)**: query with the phase's keywords (table below) plus the task's own terms (feature, model, operator, data type), and pass the hits and memory IDs to the worker in the handoff:

   ```bash
   python3 $S --query <keyword> [--query <keyword> ...] --limit 5 --describe --memory
   ```

   Workers repeat the search for their own phase; workers without an execute tool rely on the orchestrator's results and browse the listed paths with read/search.
3. **Read, then select**: read the full text of each candidate and the files it references before using it. Record every selected item (path, reason, phase) and every rejected candidate (reason) in `skills/selected-skills.md`.
4. **Nothing found**: record the roots scanned and the search terms with "no matching skill", then continue with the harness rules, the in-repo policies, official documentation and the installed tools' `--help`. Do not ask the user, do not mark a gate blocked for it, and do not clone skill repositories on your own; making more skill repositories available (clone them and set `OV_HARNESS_SKILL_ROOTS`) is a deployment choice of the user.

## Search keywords by phase

Queries are case-insensitive substring matches over the path and the file text; repeating `--query` means any keyword matches, so short stems (`profil`, `orchestrat`) work well. Always add the task's own terms.

| Phase / role | Typical need | Suggested `--query` keywords | Useful options |
|---|---|---|---|
| Orchestrator (phase 0) | Existing workflows and agents | `orchestrat`, `workflow`, `harness` | `--kind agent` |
| Materials research | Papers, model structure | model name, feature name, `transformers`, `huggingface` | |
| Industry analysis | Upstream implementations | `llama.cpp`, `vllm`, `sglang`, feature name | |
| Local code analysis | Reading GPU plugin code | `gpu plugin`, `primitive`, `ocl_v2`, `kernel_selector`, `explain`, feature terms (e.g. `moe`, `paged attention`, `kv cache`, `fully connected`, `gguf`) | `--repo` |
| Remote environment | Remote build and setup | `remote`, `ssh`, `rsync`, `build`, `driver`, `environment`, `machine` | `--kind skill`, `--kind agent` |
| Design | Architecture patterns | `design`, `new primitive`, `fuse`, `migrat`, feature terms | |
| Implementation | Kernel and C++ conventions | `opencl`, `kernel`, `cm`, `gemm`, `gemv`, `coding style`, `cpp` | `--repo ... --kind policy` |
| Performance optimization | Profiling and roofline | `roofline`, `profil`, `unitrace`, `vtune`, `cliloader`, `perf`, `hw info` | `--memory` |
| Pipeline integration test | llm_bench and accuracy | `llm_bench`, `llm-bench`, `benchmark`, `genai`, `accuracy`, `e2e` | `--repo <openvino.genai checkout>` |
| Code verification | Style, review, commit rules | `code review`, `clang-format`, `clang-tidy`, `coding style`, `commit` | `--repo ... --kind policy` |

## Harness skill library

`references/skills/` holds generic skills that ship with the harness, so it works on a new machine without any other skill repository. The [catalog](./skills/README.md) lists every skill with an English description.

- **Layout**: `<category>/<skill>/SKILL.md` (categories: `kernel`, `gemm`, `attention`, `moe`, `gguf`, `runtime`, `profiling`, `debug`, `testing`, `build-env`, `code-quality`, `design`, `process`). Each `SKILL.md` has `name` and `description` frontmatter matching its directory.
- **Self-contained**: skills refer to each other with relative links or as `<SKILLS_DIR>/<category>/<skill>` (`<SKILLS_DIR>` = `references/skills`), and scripts locate sibling skills the same way. A mention like `` `name` skill (not included) `` points to a skill outside the library; work without it or use a matching local skill found by discovery.
- **Placeholders**: machine-specific values are placeholders (`<remote-host>`, `<user>`, `<password>`, `<work-dir>`, `<openvino>`, ...) or required environment variables in scripts (`WORK_DIR`, `CLINTERCEPT_DIR`, `PROMPTS_DIR`, ...). Take real values from the task request; never write credentials back into the skills.
- **Content**: skills keep their original language; generated outputs, logs and large data files are not included, so a skill may mention a result file that you have to regenerate.
- **Maintenance**: to add a skill, create `<category>/<skill-name>/SKILL.md` and add a row to the catalog; to remove one, delete its directory and its row. Skills learned during a task are proposed in "Lessons to capture" and added only after review.
- **Distribution**: the library is git-ignored because parts of it originate from internal repositories; ship it together with the harness directory (see the harness README). `install.sh` copies it with the skill.

## Selection rules

1. Do not infer requirements from a skill's name; a hit only in the body text is a weak signal. Check that a skill is complete before relying on it (some skills are placeholders or out of date).
2. When several similar skills match, state why each was selected or excluded. If a local skill repository has a newer version of a library skill, you may use it, but record which copy was read in `skills/selected-skills.md`.
3. A skill repository may contain the same skill under both `.github/skills` and `.claude/skills` with different content; use the copy that matches the runtime (VS Code/Copilot → `.github`, Claude Code → `.claude`) and record which one was read.
4. On conflict, the in-repo policy of the target checkout wins over an external skill, and the user-approved requirement, the current OpenVINO source and the latest verifiable facts win over a specialized skill; report the conflict explicitly.
5. For commit-related skills, this harness's rule (local commit on the remote after G7 PASS, never push) is the commit authorization; still follow the skill's commit message and scope checks.
6. Skills and standalone kernel tools never replace OpenVINO plugin integration and end-to-end validation on the remote machine.
7. If a skill contains machine addresses, paths, model weights, passwords or API credentials, extract only the working method and never copy the sensitive values.

## Search quick reference

```bash
S=<skill-root>/scripts/discover_local_skills.py
python3 $S --describe --json > skills/discovery.json                                   # inventory of this machine
python3 $S --kind skill --query roofline --query int4 --limit 5 --describe --memory     # most common: ranked, with descriptions and related lessons
python3 $S --kind agent --query build --limit 3                                         # reusable agents
python3 $S --scan-workspace --query gemv --limit 3                                      # every project under OV_HARNESS_WORKSPACE
python3 $S --repo <openvino> --repo <openvino.genai> --kind policy                      # in-repo skills/policies
OV_HARNESS_SKILL_ROOTS=/opt/skills-a:/opt/skills-b python3 $S --query kernel            # other skill roots for one run
```

Results are ranked name hit > path hit > description hit > body hit count. The ranking is only a heuristic: read the full text before selecting.

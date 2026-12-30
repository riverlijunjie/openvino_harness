# Harness Memory (Lessons Learned)

Lessons accumulated across tasks, so that a new task checks them at the start and avoids known pitfalls. Contains no credentials, IPs or private paths.

The memory lives inside the installed skill directory (`<skill-root>/memory/`), so it grows with every task run from that installation. `install.sh` preserves an existing `memory/` directory when upgrading the harness. A fresh deployment ships only generic, reusable lessons and an empty `cases/` directory; one case summary is added per completed task.

## Usage rules
- **Start (phase 0)**: the orchestrator runs `python3 scripts/memory_tool.py search --query <keyword> [--tag <tag>]` (or `list`), writes the hits to the "Relevant lessons" section of `skills/selected-skills.md`, and passes them to the relevant worker agents.
- **Closeout (mandatory at the end of every task, including BLOCKED/aborted; before G8 and `final`)**: the orchestrator appends this task's new lessons with `memory_tool.py add` (or edits the matching file directly) and adds a task summary under `cases/`. When an existing entry is validated or refuted, update it in place; do not add duplicates.
- **Consistency (mandatory after every write)**: run `memory_tool.py check` (checks duplicate IDs/titles, missing fields and sensitive text, and lists entry pairs with similar tags or titles that need manual review), then read through all active entries. Two active entries must never give contradictory conclusions or actions, and no entry may conflict with harness rules such as SKILL.md, the agent files or acceptance-gates. On conflict, the side with stronger or newer evidence wins: merge, fix in place, or `supersede` the other; if they only differ in applicability, state each entry's scope explicitly.
- Fixed entry format:

  ```text
  ### L-<CATEGORY>-<NN> Title
  tags: comma, separated, tags
  Symptom: what was observed (optional for rule-type entries)
  Fact: a verified fact (use instead of, or in addition to, Action)
  Action: what to do
  Source: where the evidence comes from
  ```

  Every entry needs `tags:`, `Action:` or `Fact:`, and `Source:`. Record facts with their evidence source and distinguish measured/derived/assumption. `memory_tool.py` appends status lines automatically:
  - `Confirmed: <date> <task>`: written by `confirm` when a later task re-validates the entry.
  - `Superseded: <date> <reason>[, replaced by <ID>] (ignored by search, kept as history)`: written by `supersede`.

## Evolution mechanism (how the harness keeps growing)
1. **Produce**: every agent proposes candidates in the `## Lessons to capture` section of its report (good methods, pitfalls hit, refuted assumptions, user corrections).
2. **Review**: at closeout the orchestrator de-duplicates (`search` first), verifies the evidence (measured/derived/assumption), drops one-off or task-specific details, then runs `add`.
3. **Validate**: when a later task re-validates a lesson, run `memory_tool.py confirm --id <ID> --task <task>`; search results show "confirmed×N", and confidence rises accordingly.
4. **Retire**: when a lesson is refuted or the environment changes, run `memory_tool.py supersede --id <ID> --reason ... [--by <new ID>]`; the history is kept but marked as superseded.
5. **De-conflict**: at the end of every task run `memory_tool.py check` and read through manually, merge duplicates and remove contradictions; record the result in the "Memory updates" section of the workflow report.
6. **Share**: the whole `memory/` directory is committed/distributed together with the harness; it must not contain credentials, IPs or private paths (`add` blocks obviously sensitive text, but a manual check is still required).

## Files
| File | Content |
|---|---|
| `lessons-process.md` | Multi-agent workflow, gates, dashboard, interaction with the user |
| `lessons-remote.md` | Remote machines, builds, sync, environment |
| `lessons-perf.md` | GPU performance measurement methods, profiling tools, roofline |
| `lessons-gpu-plugin.md` | Code-level pitfalls in the OpenVINO GPU plugin/oneDNN/ocl_v2 |
| `lessons-testing.md` | Correctness/accuracy/tests/format checks |
| `cases/*.md` | One summary per completed task with reusable conclusions (empty in a fresh deployment) |

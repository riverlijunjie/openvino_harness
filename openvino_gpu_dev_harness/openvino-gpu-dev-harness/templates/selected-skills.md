# Local Skills / Agents / Harnesses Selected for This Task

| Name | Actual path | Reason for selection/scope | Version/date read | Phase used | Caveats |
|---|---|---|---|---|---|

## Discovery scope

- Inventory files (see `references/local-skill-map.md`): `skills/discovery.json`, `skills/discovery-repos.json`
- Harness skill library (`references/skills/`) skills used, and any case where a local repository copy was preferred:
- Skill roots scanned on this machine (`OV_HARNESS_SKILL_ROOTS` value or the defaults), each with status found/NOT FOUND and skill/agent/policy counts:
	- 
- Additional repositories/directories searched:
- In-repo skills/policies (`discover_local_skills.py --repo` results):
  - OpenVINO checkout:
  - OpenVINO GenAI checkout:
- Search terms/patterns used:
- Discovery script run time/command:
- Directories that could not be accessed:
- Phases where no matching skill was found (with the search terms used; continue with harness rules, in-repo policies and official docs):

> If both `.github/skills` and `.claude/skills` exist, record which mirror was actually read; do not merge the mirror paths into one unverified source.

## Exclusions and reasons

- 

> Record references only; do not copy skill text. Remove or redact any credentials, machine addresses and private paths that appear in skills.

## Relevant lessons (harness memory)

- Search command/keywords: `memory_tool.py search --query ...`
- Entry IDs hit and their effect on this task (example: L-PERF-01 → use a read-only cache flush in microbenchmarks):

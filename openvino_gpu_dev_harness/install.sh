#!/usr/bin/env bash
# Install the OpenVINO GPU plugin development harness (skill + agents) into a repository's
# customization directory, e.g. <openvino>/.github/{skills,agents}.
set -euo pipefail

SKILL_NAME="openvino-gpu-dev-harness"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
    cat <<EOF
Usage: $(basename "$0") [options] <target-repo>
       $(basename "$0") [options] --prefix <dir>

Copies ${SKILL_NAME}/ to <prefix>/skills/${SKILL_NAME}/ and agents/*.agent.md to <prefix>/agents/.
The default prefix is <target-repo>/.github (VS Code / GitHub Copilot custom agents and skills).

Options:
  --prefix DIR     Install into DIR instead of <target-repo>/.github.
  --force          Replace an existing installation. The installed memory/ directory
                   (accumulated lessons and case summaries) is kept unless --reset-memory is given.
  --reset-memory   With --force: replace the installed memory/ with the shipped one.
  --git-exclude    Add the installed paths to <target-repo>/.git/info/exclude so they never show up
                   in 'git status' or get staged by accident.
  --dry-run        Print what would be done without changing anything.
  -h, --help       Show this help.
EOF
}

target=""
prefix=""
force=0
reset_memory=0
git_exclude=0
dry_run=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --prefix) prefix="${2:?--prefix needs a directory}"; shift 2 ;;
        --force) force=1; shift ;;
        --reset-memory) reset_memory=1; shift ;;
        --git-exclude) git_exclude=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        -h|--help) usage; exit 0 ;;
        -*) echo "error: unknown option $1" >&2; usage >&2; exit 2 ;;
        *) [[ -z "$target" ]] || { echo "error: only one target repository is allowed" >&2; exit 2; }
           target="$1"; shift ;;
    esac
done

if [[ -z "$target" && -z "$prefix" ]]; then
    usage >&2
    exit 2
fi
if [[ -n "$target" ]]; then
    [[ -d "$target" ]] || { echo "error: target repository not found: $target" >&2; exit 2; }
    target="$(cd "$target" && pwd)"
    prefix="${prefix:-$target/.github}"
fi
if [[ $git_exclude -eq 1 && ( -z "$target" || ! -d "$target/.git" ) ]]; then
    echo "error: --git-exclude needs a <target-repo> with a .git directory" >&2
    exit 2
fi
if [[ $reset_memory -eq 1 && $force -eq 0 ]]; then
    echo "error: --reset-memory only makes sense together with --force" >&2
    exit 2
fi

command -v python3 >/dev/null 2>&1 || echo "warning: python3 not found; the harness scripts need Python >= 3.8" >&2
if command -v python3 >/dev/null 2>&1 && ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))'; then
    echo "warning: python3 is older than 3.8; the harness scripts need Python >= 3.8" >&2
fi

skill_src="$HERE/$SKILL_NAME"
skill_dst="$prefix/skills/$SKILL_NAME"
agents_dst="$prefix/agents"
[[ -f "$skill_src/SKILL.md" ]] || { echo "error: $skill_src/SKILL.md not found; run this script from the harness directory" >&2; exit 2; }
shopt -s nullglob
agent_files=("$HERE"/agents/*.agent.md)
shopt -u nullglob
[[ ${#agent_files[@]} -gt 0 ]] || { echo "error: no agents found in $HERE/agents" >&2; exit 2; }

conflicts=()
[[ -e "$skill_dst" ]] && conflicts+=("$skill_dst")
for file in "${agent_files[@]}"; do
    [[ -e "$agents_dst/$(basename "$file")" ]] && conflicts+=("$agents_dst/$(basename "$file")")
done
if [[ ${#conflicts[@]} -gt 0 && $force -eq 0 ]]; then
    echo "error: already installed (use --force to upgrade; memory/ is kept):" >&2
    printf '  %s\n' "${conflicts[@]}" >&2
    exit 1
fi

run() {
    if [[ $dry_run -eq 1 ]]; then
        echo "+ $*"
    else
        "$@"
    fi
}

keep_memory=""
if [[ -d "$skill_dst" ]]; then
    if [[ $reset_memory -eq 0 && -d "$skill_dst/memory" ]]; then
        if [[ $dry_run -eq 1 ]]; then keep_memory="<tmp-backup>"; else keep_memory="$(mktemp -d)"; fi
        run cp -a "$skill_dst/memory" "$keep_memory/"
    fi
    run rm -rf "$skill_dst"
fi
run mkdir -p "$prefix/skills" "$agents_dst"
run cp -R "$skill_src" "$skill_dst"
run find "$skill_dst" -name __pycache__ -type d -prune -exec rm -rf {} +
if [[ -n "$keep_memory" ]]; then
    run rm -rf "$skill_dst/memory"
    run cp -a "$keep_memory/memory" "$skill_dst/memory"
    run rm -rf "$keep_memory"
fi
for file in "${agent_files[@]}"; do
    run cp "$file" "$agents_dst/"
done

if [[ $git_exclude -eq 1 ]]; then
    exclude="$target/.git/info/exclude"
    entries=("/${skill_dst#"$target"/}/")
    for file in "${agent_files[@]}"; do
        entries+=("/${agents_dst#"$target"/}/$(basename "$file")")
    done
    for entry in "${entries[@]}"; do
        if ! grep -qxF "$entry" "$exclude" 2>/dev/null; then
            if [[ $dry_run -eq 1 ]]; then
                echo "+ echo '$entry' >> $exclude"
            else
                mkdir -p "$(dirname "$exclude")"
                echo "$entry" >> "$exclude"
            fi
        fi
    done
fi

[[ $dry_run -eq 1 ]] && { echo "(dry run, nothing changed)"; exit 0; }
echo "Installed skill:  $skill_dst"
echo "Installed agents: $agents_dst (${#agent_files[@]} files)"
[[ -n "$keep_memory" ]] && echo "Kept existing memory: $skill_dst/memory"
if [[ -f "$skill_dst/references/skills/README.md" ]]; then
    echo "Skill library:    $skill_dst/references/skills (catalog: README.md)"
else
    echo "Skill library:    missing - copy references/skills/ from a full harness archive (it is git-ignored)"
fi
cat <<EOF

Next steps:
  1. Pick the agent 'openvino-gpu-plugin-orchestrator' in chat, or run /${SKILL_NAME}.
  2. Optional: export OV_HARNESS_SKILL_ROOTS=<root1>:<root2>  (local skill repositories to search)
  3. Create a task workspace outside the source tree:
       python3 $skill_dst/scripts/init_task.py --work-root <work-root> --slug <task-slug>
EOF

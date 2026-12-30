#!/usr/bin/env python3
"""Discover local OpenVINO/GPU skills and related agent customization files."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
from typing import Iterable


# Default skill roots; override with OV_HARNESS_SKILL_ROOTS (os.pathsep-separated paths).
SKILL_ROOTS_ENV = "OV_HARNESS_SKILL_ROOTS"
WORKSPACE_ENV = "OV_HARNESS_WORKSPACE"
WORKSPACE_ROOT = Path(os.environ.get(WORKSPACE_ENV) or Path.home() / "workspace").expanduser()
_DEFAULT_ROOT_NAMES = (
    "frameworks.ai.openvino.llm.prc-skills",
    "openvino-gpu-plugin-skills",
    "openvino.skills",
)


def default_roots() -> tuple[tuple[str, Path], ...]:
    configured = os.environ.get(SKILL_ROOTS_ENV, "")
    if configured.strip():
        paths = [Path(item).expanduser() for item in configured.split(os.pathsep) if item.strip()]
        return tuple((path.name or str(path), path) for path in paths)
    return tuple((name, WORKSPACE_ROOT / name) for name in _DEFAULT_ROOT_NAMES)


DEFAULT_ROOTS = default_roots()
# Per-user customization locations (searched when present).
USER_ROOTS = (
    ("claude-user", Path.home() / ".claude/skills"),
    ("claude-user-agents", Path.home() / ".claude/agents"),
    ("claude-plugins", Path.home() / ".claude/plugins"),
    ("agents-user", Path.home() / ".agents"),
    ("copilot-user", Path.home() / ".copilot"),
)
# The harness itself: its skill dir, plus the agents dir in the source layout (<harness>/agents)
# or in an installed layout (<repo>/.github/agents next to <repo>/.github/skills/<skill>).
_SKILL_DIR = Path(__file__).resolve().parents[1]
HARNESS_DIRS = (_SKILL_DIR, _SKILL_DIR.parent / "agents", _SKILL_DIR.parent.parent / "agents")
# Generic skill library shipped with the harness (<category>/<skill>/SKILL.md).
SKILLS_LIB = _SKILL_DIR / "references" / "skills"
SKILLS_LIB_LABEL = "harness-skills"
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
}
KINDS = ("skill", "agent", "instruction", "prompt", "policy")
REPO_DIRS = (
    ".claude/skills",
    ".agents/skills",
    ".github/skills",
    ".github/agents",
    ".github/instructions",
    ".github/prompts",
)
REPO_POLICY_FILES = ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md")


def classify(filename: str) -> str | None:
    if filename == "SKILL.md":
        return "skill"
    if filename.endswith(".agent.md"):
        return "agent"
    if filename.endswith(".instructions.md"):
        return "instruction"
    if filename.endswith(".prompt.md"):
        return "prompt"
    return None


def is_task_workspace(path: Path) -> bool:
    """Task workspaces created by init_task.py hold source checkouts and reports, not skills."""
    return (path / "00_request.md").is_file() and (path / "dashboard").is_dir()


def is_skill_library(path: Path) -> bool:
    """The harness skill library is scanned only as its own source, never as part of another root."""
    try:
        return path.resolve() == SKILLS_LIB.resolve()
    except OSError:
        return False


def candidates(root: Path) -> Iterable[Path]:
    for current, dirs, filenames in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            name
            for name in dirs
            if name not in SKIP_DIRS
            and not is_task_workspace(Path(current) / name)
            and not is_skill_library(Path(current) / name)
        )
        for filename in filenames:
            if classify(filename):
                yield Path(current) / filename


def repo_candidates(repo: Path) -> Iterable[tuple[str, Path]]:
    seen: set[Path] = set()
    for relative in REPO_DIRS:
        directory = repo / relative
        if not directory.is_dir():
            continue
        real = directory.resolve()
        # OpenVINO's .agents/skills is a symlink to .claude/skills.
        if real in seen:
            continue
        seen.add(real)
        for path in candidates(real):
            yield classify(path.name), path
    for relative in REPO_POLICY_FILES:
        path = repo / relative
        if path.is_file():
            yield "policy", path


def matches_query(path: Path, queries: list[str]) -> bool:
    if any(query in str(path).casefold() for query in queries):
        return True
    try:
        text = path.read_text(encoding="utf-8", errors="replace").casefold()
    except OSError as error:
        print(f"  WARNING: cannot read {path}: {error}", file=sys.stderr)
        return False
    return any(query in text for query in queries)


FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---", re.S)


def describe(path: Path) -> tuple[str, str]:
    """Return (name, description) from YAML-ish frontmatter; empty strings if absent."""
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:4000]
    except OSError:
        return "", ""
    match = FRONTMATTER.match(head)
    fields = {}
    if match:
        lines = match[1].splitlines()
        for index, line in enumerate(lines):
            key, _, value = line.partition(":")
            key, value = key.strip(), value.strip()
            if key not in ("name", "description") or line.startswith(" "):
                continue
            if value in ("|", ">", "|-", ">-", ""):  # block scalar: take following indented lines
                block = []
                for follow in lines[index + 1:]:
                    if follow.strip() and not follow.startswith((" ", "\t")):
                        break
                    block.append(follow.strip())
                value = " ".join(part for part in block if part)
            if value:
                fields[key] = value.strip("\"'")
    return fields.get("name", path.parent.name), fields.get("description", "")


def relevance(path: Path, queries: list[str]) -> int:
    """Rank: name/path hit > description hit > body hit."""
    if not queries:
        return 0
    name, description = describe(path)
    try:
        body = path.read_text(encoding="utf-8", errors="replace").casefold()
    except OSError:
        body = ""
    total = 0
    for query in queries:
        total += 5 * (query in name.casefold()) + 3 * (query in str(path).casefold())
        total += 3 * (query in description.casefold()) + min(body.count(query), 5)
    return total


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Search the configured local OpenVINO skill roots without copying or "
            "modifying any discovered files."
        )
    )
    parser.add_argument(
        "--query",
        action="append",
        default=[],
        help="Case-insensitive substring searched in paths and file text; repeat for OR matching.",
    )
    parser.add_argument(
        "--kind",
        choices=("all", *KINDS),
        default="all",
        help="Limit results to a customization type (default: all).",
    )
    parser.add_argument(
        "--root",
        action="append",
        type=Path,
        default=[],
        help=f"Additional search root; the configured skill roots (${SKILL_ROOTS_ENV} or the defaults) are always included.",
    )
    parser.add_argument(
        "--repo",
        action="append",
        type=Path,
        default=[],
        help=(
            "OpenVINO/GenAI checkout whose in-repo skills and policies "
            "(.claude, .agents, .github, AGENTS.md, CLAUDE.md) are listed."
        ),
    )
    parser.add_argument(
        "--scan-workspace",
        action="store_true",
        help=f"Also scan every directory under ${WORKSPACE_ENV} (default ~/workspace; slower, finds skills in other projects).",
    )
    parser.add_argument(
        "--no-user",
        action="store_true",
        help="Skip per-user locations (~/.claude/skills, ~/.claude/agents, ~/.claude/plugins, ...).",
    )
    parser.add_argument("--limit", type=int, default=0, help="Show at most N best-ranked hits per root (0 = all).")
    parser.add_argument("--describe", action="store_true", help="Print name and description for each hit.")
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    parser.add_argument(
        "--memory",
        action="store_true",
        help="Also search the harness memory (lessons learned) for the same queries.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    queries = [query.casefold() for query in args.query if query.strip()]
    sources = [(label, path, False) for label, path in DEFAULT_ROOTS]
    sources.extend((f"harness/{path.name}", path, False) for path in HARNESS_DIRS)
    sources.append((SKILLS_LIB_LABEL, SKILLS_LIB, False))
    if not args.no_user:
        sources.extend((label, path, False) for label, path in USER_ROOTS)
    sources.extend((f"additional root {index}", path, False) for index, path in enumerate(args.root, 1))
    sources.extend((f"repo {index}", path, True) for index, path in enumerate(args.repo, 1))
    if args.scan_workspace and WORKSPACE_ROOT.is_dir():
        known = {path.expanduser().resolve() for _, path, _ in sources}
        for child in sorted(WORKSPACE_ROOT.iterdir()):
            if child.is_dir() and child.resolve() not in known and child.name not in SKIP_DIRS:
                sources.append((f"workspace/{child.name}", child, False))

    found_roots = 0
    report = []
    seen_files: set[Path] = set()
    for label, configured_root, is_repo in sources:
        root = configured_root.expanduser().resolve()
        is_default = label in {name for name, _ in DEFAULT_ROOTS}
        if not root.is_dir():
            if is_default:
                report.append({"root": label, "path": str(root), "missing": True, "hits": []})
            continue

        found_roots += 1
        entries = repo_candidates(root) if is_repo else ((classify(path.name), path) for path in candidates(root))
        selected = [
            (kind, path)
            for kind, path in entries
            if path.resolve() not in seen_files
            and (args.kind == "all" or kind == args.kind) and (not queries or matches_query(path, queries))
        ]
        seen_files.update(path.resolve() for _, path in selected)
        selected.sort(key=lambda item: (-relevance(item[1], queries), str(item[1])))
        total = len(selected)
        if args.limit:
            selected = selected[: args.limit]
        hits = []
        for kind, path in selected:
            name, description = describe(path)
            hit = {"kind": kind, "path": str(path), "name": name, "description": description,
                   "score": relevance(path, queries)}
            hits.append(hit)
        if hits or is_default:
            report.append({"root": label, "path": str(root), "total": total, "hits": hits})

    memory_hits = []
    if args.memory:
        import subprocess

        tool = Path(__file__).resolve().parent / "memory_tool.py"
        command = [sys.executable, str(tool), "search"]
        for query in args.query:
            command += ["--query", query]
        completed = subprocess.run(command + ["--brief"], capture_output=True, text=True, check=False)
        memory_hits = [line for line in completed.stdout.splitlines() if line.startswith("## ")]

    if args.json:
        print(json.dumps({"roots": report, "memory": memory_hits}, ensure_ascii=False, indent=2))
    else:
        for entry in report:
            print(f"## {entry['root']}: {entry['path']}")
            if entry.get("missing"):
                print("  NOT FOUND")
                continue
            shown = f"{len(entry['hits'])} of {entry['total']}" if args.limit else str(entry["total"])
            print(f"  {shown} matching file(s)")
            for hit in entry["hits"]:
                suffix = f"  (score {hit['score']})" if queries else ""
                print(f"- [{hit['kind']}] {hit['path']}{suffix}")
                if args.describe and hit["description"]:
                    print(f"    {hit['name']}: {hit['description'][:160]}")
        if args.memory:
            print("## harness memory (lessons)")
            for line in memory_hits or ["  (no matching lessons)"]:
                print(line)

    if not found_roots:
        print("error: none of the configured roots exists", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Initialize an isolated, evidence-oriented work area for an OpenVINO GPU plugin task."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re
import shutil
import sys

from task_state import DASHBOARD_DIR, METRICS_FILE, STATE_FILE, USAGE_FILE, apply_models, initialize_state, resolve_models


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = PACKAGE_ROOT / "templates"

DIRECTORIES = (
    "research",
    "research/upstream_code",
    "research/model_architecture",
    "research/industry",
    "analysis",
    "remote",
    "skills",
    "source/openvino",
    "design",
    "implementation",
    "tests/unit",
    "tests/integration",
    "tests/pipeline",
    "logs/performance",
    "logs/integration",
    "results",
    "verification",
)

FILES = {
    "00_request.md": "task-request.md",
    "status.md": "task-status.md",
    "evidence-ledger.md": "evidence-ledger.md",
    "research/materials.md": "research-report.md",
    "research/industry-implementations.md": "research-report.md",
    "research/model_architecture/model-analysis.md": "research-report.md",
    "analysis/openvino-code-analysis.md": "analysis-report.md",
    "remote/remote-env-report.md": "remote-env-report.md",
    "skills/selected-skills.md": "selected-skills.md",
    "source/openvino/README.md": "openvino-context.md",
    "design/design.md": "design-document.md",
    "design/design-review.md": "design-review.md",
    "implementation/implementation-report.md": "agent-handoff.md",
    "results/performance-report.md": "performance-report.md",
    "results/integration-report.md": "validation-report.md",
    "verification/code-verification.md": "validation-report.md",
    "report/workflow-report.md": "workflow-report.md",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a dated OpenVINO GPU plugin task workspace. "
            "The initializer does not clone repositories or overwrite existing paths."
        )
    )
    parser.add_argument(
        "--work-root",
        required=True,
        type=Path,
        help="Persistent parent directory for task workspaces (not the OpenVINO source tree).",
    )
    parser.add_argument(
        "--slug",
        required=True,
        help="Short lowercase task identifier using only letters, digits, and hyphens.",
    )
    parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="Task date in YYYY-MM-DD format (default: today).",
    )
    parser.add_argument(
        "--model-family",
        default=None,
        help="Model family for the agents, e.g. claude or gemini (see references/model-profiles.json; default from that file).",
    )
    parser.add_argument(
        "--model-override",
        action="append",
        default=[],
        metavar="AGENT=TIER|FAMILY:TIER",
        help="Per-agent model tier override, repeatable.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the planned paths without creating files or directories.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", args.slug):
        print("error: --slug must be 1-63 lowercase letters/digits/hyphens and start alphanumeric", file=sys.stderr)
        return 2
    try:
        task_date = date.fromisoformat(args.date)
    except ValueError:
        print("error: --date must be a valid YYYY-MM-DD date", file=sys.stderr)
        return 2
    if task_date.isoformat() != args.date:
        print("error: --date must use YYYY-MM-DD format", file=sys.stderr)
        return 2

    try:
        resolve_models(args.model_family, args.model_override)
    except (ValueError, OSError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    work_root = args.work_root.expanduser().resolve()
    destination = work_root / f"{args.date}_{args.slug}"
    if destination.exists():
        print(f"error: destination already exists; refusing to overwrite: {destination}", file=sys.stderr)
        return 2

    planned_paths = [destination / item for item in DIRECTORIES]
    planned_paths.extend(destination / item for item in FILES)
    planned_paths.extend(destination / DASHBOARD_DIR / name for name in (STATE_FILE, METRICS_FILE, USAGE_FILE))
    if args.dry_run:
        print(f"Task workspace: {destination}")
        for path in planned_paths:
            print(f"  {path}")
        return 0

    if not TEMPLATES.is_dir():
        print(f"error: template directory not found: {TEMPLATES}", file=sys.stderr)
        return 2
    missing_templates = sorted(
        name for name in set(FILES.values()) if not (TEMPLATES / name).is_file()
    )
    if missing_templates:
        print(
            "error: missing task templates: " + ", ".join(missing_templates),
            file=sys.stderr,
        )
        return 2

    try:
        destination.mkdir(parents=True, exist_ok=False)
        for relative_dir in DIRECTORIES:
            (destination / relative_dir).mkdir(parents=True, exist_ok=True)
        for relative_file, template_name in FILES.items():
            source = TEMPLATES / template_name
            if not source.is_file():
                raise FileNotFoundError(f"missing template: {source}")
            target = destination / relative_file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        initialize_state(destination, args.slug)
        apply_models(destination, args.model_family, args.model_override)
    except (OSError, FileNotFoundError) as error:
        print(f"error: could not initialize task workspace: {error}", file=sys.stderr)
        return 1

    print(f"Created task workspace: {destination}")
    print(f"Model assignment: {destination / 'model-assignment.md'}")
    print("No repository was cloned and no OpenVINO source files were changed.")
    print(f"Dashboard: python3 {Path(__file__).with_name('dashboard_server.py')} --workspace {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

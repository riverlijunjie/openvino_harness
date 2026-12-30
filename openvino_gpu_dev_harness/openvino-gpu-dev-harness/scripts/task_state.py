#!/usr/bin/env python3
"""Record workflow progress and performance metrics consumed by the live task dashboard."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Iterator

try:
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None


DASHBOARD_DIR = "dashboard"
STATE_FILE = "state.json"
METRICS_FILE = "metrics.jsonl"
USAGE_FILE = "usage.jsonl"
LOCK_FILE = ".lock"
MAX_EVENTS = 500
MAX_KERNEL_ENTRIES = 10

GATES = (
    ("G0", "Request/environment"),
    ("G1", "Research/current state/remote env"),
    ("G2", "Design"),
    ("G3", "Independent design review"),
    ("G4", "Implementation/correctness"),
    ("G5", "Performance"),
    ("G6", "Pipeline"),
    ("G7", "Code verification"),
    ("G8", "Closeout"),
)
GATE_STATUSES = ("NOT RUN", "IN PROGRESS", "PASS", "PASS WITH CONDITIONS", "BLOCKED", "N/A")
AGENTS = (
    ("openvino-gpu-plugin-orchestrator", 0, "Orchestrator"),
    ("gpu-plugin-materials-researcher", 1, "Materials research"),
    ("gpu-plugin-industry-analyst", 1, "Industry analysis"),
    ("openvino-gpu-code-analyst", 1, "Local code analysis"),
    ("gpu-plugin-remote-env-preparer", 1, "Remote test environment"),
    ("gpu-plugin-design-planner", 2, "Design planning"),
    ("gpu-plugin-design-reviewer", 2, "Design review"),
    ("gpu-plugin-implementer", 2, "Implementation"),
    ("gpu-plugin-performance-optimizer", 3, "Performance optimization"),
    ("gpu-plugin-pipeline-tester", 3, "Pipeline integration test"),
    ("gpu-plugin-code-verifier", 4, "Code verification"),
)
AGENT_STATUSES = ("PENDING", "RUNNING", "DONE", "BLOCKED", "FAILED")
TERMINAL_AGENT_STATUSES = ("DONE", "BLOCKED", "FAILED")
# measured / derived / estimated (assumption or estimate); same labels as the evidence ledger.
METRIC_KINDS = ("measured", "derived", "estimated")
# reported = usage returned by the runtime/API, estimated = approximated, e.g. from text length.
TOKEN_KINDS = ("reported", "estimated")
KERNEL_STAGES = ("prefill", "decode_30")
EVENT_LEVELS = ("info", "warn", "error")
TIME_UNITS = {"ns", "us", "ms", "s"}
MEMORY_UNITS = {"b", "kb", "kib", "mb", "mib", "gb", "gib"}
FIELD_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def dashboard_dir(workspace: Path) -> Path:
    return workspace / DASHBOARD_DIR


def initial_state(task_name: str) -> dict[str, Any]:
    timestamp = now()
    return {
        "schema": 1,
        "task": {"name": task_name, "created_at": timestamp},
        "updated_at": timestamp,
        "gates": {
            gate_id: {"name": name, "status": "NOT RUN", "evidence": "", "note": "", "updated_at": ""}
            for gate_id, name in GATES
        },
        "agents": {
            name: {
                "label": label,
                "phase": phase,
                "status": "PENDING",
                "runs": 0,
                "started_at": "",
                "ended_at": "",
                "output": "",
                "note": "",
            }
            for name, phase, label in AGENTS
        },
        "kernels": {},
        "final": {"status": "", "summary": "", "report": "", "updated_at": ""},
        "events": [{"ts": timestamp, "level": "info", "message": "Task dashboard initialized"}],
    }


@contextmanager
def locked(workspace: Path) -> Iterator[None]:
    directory = dashboard_dir(workspace)
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / LOCK_FILE, "a+b") as handle:
        if fcntl:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        elif msvcrt:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            elif msvcrt:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
        temporary = Path(handle.name)
    os.replace(temporary, path)


def load_state(workspace: Path) -> dict[str, Any]:
    path = dashboard_dir(workspace) / STATE_FILE
    if not path.is_file():
        raise FileNotFoundError(f"dashboard state not found: {path} (run the 'init' command first)")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def initialize_state(workspace: Path, task_name: str) -> Path:
    """Create the dashboard state for a task workspace; refuses to overwrite existing state."""
    path = dashboard_dir(workspace) / STATE_FILE
    with locked(workspace):
        if path.exists():
            raise FileExistsError(f"dashboard state already exists: {path}")
        write_json_atomic(path, initial_state(task_name))
        (dashboard_dir(workspace) / METRICS_FILE).touch()
        (dashboard_dir(workspace) / USAGE_FILE).touch()
    return path


def add_event(state: dict[str, Any], level: str, message: str) -> None:
    state["events"].append({"ts": now(), "level": level, "message": message})
    del state["events"][:-MAX_EVENTS]


def update(workspace: Path, mutate) -> None:
    with locked(workspace):
        state = load_state(workspace)
        mutate(state)
        state["updated_at"] = now()
        write_json_atomic(dashboard_dir(workspace) / STATE_FILE, state)


def cmd_init(args: argparse.Namespace) -> None:
    path = initialize_state(args.workspace, args.task or args.workspace.name)
    print(f"Initialized dashboard state: {path}")


MODEL_PROFILES = Path(__file__).resolve().parent.parent / "references" / "model-profiles.json"


def load_model_profiles() -> dict[str, Any]:
    return json.loads(MODEL_PROFILES.read_text(encoding="utf-8"))


def resolve_models(family: str | None, overrides: list[str] | None = None) -> tuple[str, dict[str, tuple[str, str]]]:
    """Return (family, {agent: (tier, model)}). Overrides: AGENT=TIER or AGENT=FAMILY:TIER."""
    profiles = load_model_profiles()
    family = family or profiles["default_family"]
    if family not in profiles["families"]:
        raise ValueError(f"unknown model family '{family}', choose from {sorted(profiles['families'])}")
    assignment = {}
    for agent, tier in profiles["role_tiers"].items():
        assignment[agent] = (family, tier)
    for item in overrides or []:
        agent, separator, spec = item.partition("=")
        if not separator or agent not in assignment:
            raise ValueError(f"invalid --override '{item}', expected AGENT=TIER or AGENT=FAMILY:TIER with a known agent")
        fam, _, tier = spec.rpartition(":")
        assignment[agent] = (fam or family, tier)
    resolved = {}
    for agent, (fam, tier) in assignment.items():
        if fam not in profiles["families"] or tier not in profiles["families"][fam]["tiers"]:
            raise ValueError(f"unknown family/tier '{fam}:{tier}' for {agent}")
        resolved[agent] = (tier, profiles["families"][fam]["tiers"][tier])
    return family, resolved


def apply_models(workspace: Path, family: str | None, overrides: list[str] | None = None) -> dict[str, tuple[str, str]]:
    family, resolved = resolve_models(family, overrides)

    def mutate(state: dict[str, Any]) -> None:
        state["task"]["model_family"] = family
        for agent, (tier, model) in resolved.items():
            state["agents"][agent]["model"] = model
            state["agents"][agent]["model_tier"] = tier
        add_event(state, "info", f"Model family: {family} (" + "; ".join(f"{a.split('-', 2)[-1]}={t}" for a, (t, _) in resolved.items()) + ")")

    update(workspace, mutate)
    profiles = load_model_profiles()
    labels = profiles.get("tier_labels", {})
    lines = [f"# Model assignment (family: {family})", "", "| agent | tier | model (preference) |", "|---|---|---|"]
    lines += [f"| {agent} | {labels.get(tier, tier)} (`{tier}`) | {model} |" for agent, (tier, model) in resolved.items()]
    fallback = profiles.get("fallback_model", "")
    policy = profiles.get("fallback_policy", {})
    lines += ["", "Model names are preferences: if the runtime does not offer a model, use the closest model of the same tier and record the model actually used with `tokens --model`."]
    if fallback:
        lines += [
            "",
            f"## Fallback model: {fallback}",
            "",
            f"On a model call timeout, retry {policy.get('retry_before_switch', 1)} time(s); {policy.get('consecutive_timeouts_to_switch', 2)} consecutive timeouts "
            "mean a persistent timeout: for the rest of the task the fallback model replaces that model for every agent that uses it, "
            "without asking the user. Probe the original model once per phase and switch back if it succeeds. "
            "Record every switch/recovery with `task_state.py event` and in the workflow report's \"Automatic decisions\" section.",
        ]
    lines.append("")
    (Path(workspace) / "model-assignment.md").write_text("\n".join(lines), encoding="utf-8")
    return resolved


def cmd_models(args: argparse.Namespace) -> None:
    if args.list:
        profiles = load_model_profiles()
        labels = profiles.get("tier_labels", {})
        print(f"default family: {profiles['default_family']}")
        for name, family in profiles["families"].items():
            print(f"{name}: {family['label']}")
            for tier, model in family["tiers"].items():
                print(f"  {tier} ({labels.get(tier, tier)}): {model}")
        print("role tiers:")
        for agent, tier in profiles["role_tiers"].items():
            print(f"  {agent}: {tier} ({labels.get(tier, tier)})")
        return
    if args.workspace is None:
        raise ValueError("--workspace is required unless --list is given")
    resolved = apply_models(args.workspace, args.family, args.override)
    for agent, (tier, model) in resolved.items():
        print(f"{agent}: {tier} -> {model}")


def cmd_task(args: argparse.Namespace) -> None:
    fields: dict[str, str] = {}
    for item in args.set:
        key, separator, value = item.partition("=")
        if not separator or not FIELD_KEY.fullmatch(key):
            raise ValueError(f"invalid --set '{item}', expected key=value with a lowercase snake_case key")
        fields[key] = value

    def mutate(state: dict[str, Any]) -> None:
        state["task"].update(fields)
        add_event(state, "info", "Task info updated: " + ", ".join(f"{k}={v}" for k, v in fields.items()))

    update(args.workspace, mutate)


def cmd_gate(args: argparse.Namespace) -> None:
    def mutate(state: dict[str, Any]) -> None:
        gate = state["gates"][args.id]
        gate.update(status=args.status, updated_at=now())
        if args.evidence is not None:
            gate["evidence"] = args.evidence
        if args.note is not None:
            gate["note"] = args.note
        level = "error" if args.status == "BLOCKED" else "info"
        add_event(state, level, f"Gate {args.id} {gate['name']} → {args.status}" + (f": {args.note}" if args.note else ""))

    update(args.workspace, mutate)


def cmd_agent(args: argparse.Namespace) -> None:
    def mutate(state: dict[str, Any]) -> None:
        agent = state["agents"][args.name]
        if args.status == "RUNNING":
            agent.update(started_at=now(), ended_at="")
            agent["runs"] = agent.get("runs", 0) + 1
        elif args.status in TERMINAL_AGENT_STATUSES:
            agent["ended_at"] = now()
        agent["status"] = args.status
        if args.output is not None:
            agent["output"] = args.output
        if args.note is not None:
            agent["note"] = args.note
        level = {"BLOCKED": "warn", "FAILED": "error"}.get(args.status, "info")
        add_event(state, level, f"{agent['label']} ({args.name}) → {args.status}" + (f": {args.note}" if args.note else ""))

    update(args.workspace, mutate)


def cmd_metric(args: argparse.Namespace) -> None:
    unit = args.unit.lower().split("/")[0]  # "ms/token" is still a time unit
    better = args.better or ("lower" if unit in TIME_UNITS | MEMORY_UNITS else "higher")
    record = {
        "ts": now(),
        "name": args.name,
        "value": args.value,
        "unit": args.unit,
        "kind": args.kind,
        "stage": args.stage,
        "better": better,
        "source": args.source or "",
        "scenario": args.scenario or "",
        "note": args.note or "",
    }

    def mutate(state: dict[str, Any]) -> None:
        with open(dashboard_dir(args.workspace) / METRICS_FILE, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        add_event(state, "info", f"Metric {args.name}[{args.stage}] = {args.value:g} {args.unit} ({args.kind})")

    update(args.workspace, mutate)


def cmd_kernels(args: argparse.Namespace) -> None:
    notes: dict[int, str] = {}
    for item in args.note or []:
        rank_text, _, text = item.partition("=")
        if not rank_text.strip().isdigit() or not text.strip():
            raise ValueError("--note must look like RANK=TEXT, e.g. '1=headroom: only 65% of peak bandwidth'")
        notes[int(rank_text)] = text.strip()[:200]
    entries = []
    for rank, (name, calls, total_ms, share) in enumerate(args.entry, 1):
        entry = {"rank": rank, "name": name, "calls": int(calls), "total_ms": float(total_ms), "share_pct": float(share)}
        if rank in notes:
            entry["note"] = notes[rank]
        entries.append(entry)
    if len(entries) > MAX_KERNEL_ENTRIES:
        raise ValueError(f"at most {MAX_KERNEL_ENTRIES} --entry values are supported")

    def mutate(state: dict[str, Any]) -> None:
        state["kernels"].setdefault(args.label, {})[args.stage] = {
            "source": args.source or "",
            "updated_at": now(),
            "entries": entries,
        }
        top = entries[0] if entries else None
        summary = f"{top['name']} {top['share_pct']:g}%" if top else "no data"
        add_event(state, "info", f"Top kernels [{args.label}/{args.stage}] updated: {summary}")

    update(args.workspace, mutate)


def cmd_tokens(args: argparse.Namespace) -> None:
    counts = {"input": args.input, "output": args.output, "cached": args.cached}
    if any(value < 0 for value in counts.values()):
        raise ValueError("token counts must be non-negative")
    record = {
        "ts": now(),
        "agent": args.agent,
        "model": args.model or "",
        "kind": args.kind,
        **counts,
        "total": args.input + args.output,
        "note": args.note or "",
    }

    def mutate(state: dict[str, Any]) -> None:
        with open(dashboard_dir(args.workspace) / USAGE_FILE, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        label = state["agents"][args.agent]["label"]
        add_event(state, "info", f"Tokens: {label} +{record['total']:,} (input {args.input:,} / output {args.output:,}, {args.kind})")

    update(args.workspace, mutate)


def cmd_event(args: argparse.Namespace) -> None:
    update(args.workspace, lambda state: add_event(state, args.level, args.message))


def cmd_final(args: argparse.Namespace) -> None:
    def mutate(state: dict[str, Any]) -> None:
        state["final"] = {
            "status": args.status,
            "summary": args.summary,
            "report": args.report or "",
            "remote_host": args.commit_host or "",
            "commit": args.commit or "",
            "updated_at": now(),
        }
        suffix = f" · remote commit {args.commit[:12]}" if args.commit else ""
        add_event(state, "error" if args.status == "BLOCKED" else "info", f"Final result → {args.status}{suffix}")

    update(args.workspace, mutate)


def cmd_show(args: argparse.Namespace) -> None:
    print(json.dumps(load_state(args.workspace), ensure_ascii=False, indent=2))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Update the live dashboard state of an OpenVINO GPU plugin task workspace.")
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, handler, help_text: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("--workspace", required=True, type=Path, help="Task workspace created by init_task.py.")
        sp.set_defaults(handler=handler)
        return sp

    sp = command("init", cmd_init, "Create dashboard/state.json for a workspace.")
    sp.add_argument("--task", help="Display name of the task (default: workspace directory name).")

    sp = command("models", cmd_models, "Choose the model family and assign per-agent model tiers (see references/model-profiles.json).")
    sp.set_defaults(handler=cmd_models)
    sp.add_argument("--family", help="Model family key from model-profiles.json (default: the file's default_family).")
    sp.add_argument("--override", action="append", metavar="AGENT=TIER|FAMILY:TIER", help="Per-agent override, repeatable.")
    sp.add_argument("--list", action="store_true", help="Only print families, tiers and role mapping.")
    for action in sp._actions:
        if action.dest == "workspace":
            action.required = False

    sp = command("task", cmd_task, "Set task fields such as remote_host, openvino_commit, model, loop_round, token_budget.")
    sp.add_argument("--set", action="append", required=True, metavar="KEY=VALUE")

    sp = command("gate", cmd_gate, "Update a gate status.")
    sp.add_argument("--id", required=True, choices=[gate_id for gate_id, _ in GATES])
    sp.add_argument("--status", required=True, choices=GATE_STATUSES)
    sp.add_argument("--evidence", help="Report path or evidence reference.")
    sp.add_argument("--note")

    sp = command("agent", cmd_agent, "Update an agent status.")
    sp.add_argument("--name", required=True, choices=[name for name, _, _ in AGENTS])
    sp.add_argument("--status", required=True, choices=AGENT_STATUSES)
    sp.add_argument("--output", help="Report written by the agent.")
    sp.add_argument("--note")

    sp = command("metric", cmd_metric, "Append a performance or accuracy metric sample.")
    sp.add_argument("--name", required=True, help="e.g. first_token_latency, second_token_latency, throughput, kernel_time.")
    sp.add_argument("--value", required=True, type=float)
    sp.add_argument("--unit", required=True)
    sp.add_argument("--kind", required=True, choices=METRIC_KINDS, help="measured (on target hardware), derived (computed from stated premises), estimated (assumption/estimate, e.g. theoretical roofline).")
    sp.add_argument("--stage", required=True, help="e.g. baseline, impl, opt-1, opt-2, final.")
    sp.add_argument("--better", choices=("lower", "higher"), help="Default: lower for time and memory-size units, otherwise higher.")
    sp.add_argument("--source", help="e.g. llm_bench, unitrace, vtune, cliloader, gtest.")
    sp.add_argument("--scenario", help="Model/shape/token configuration.")
    sp.add_argument("--note")

    sp = command("kernels", cmd_kernels, "Replace the ranked top kernel table for a stage.")
    sp.add_argument("--label", required=True, help="Run label, e.g. baseline or opt-1.")
    sp.add_argument("--stage", required=True, choices=KERNEL_STAGES)
    sp.add_argument("--entry", action="append", required=True, nargs=4, metavar=("NAME", "CALLS", "TOTAL_MS", "SHARE_PCT"))
    sp.add_argument("--note", action="append", metavar="RANK=TEXT",
                    help="Optimization-headroom verdict for the kernel at RANK (required for kernels above 10%% share).")
    sp.add_argument("--source", help="unitrace or vtune.")

    sp = command("tokens", cmd_tokens, "Append model token usage of one agent invocation.")
    sp.add_argument("--agent", required=True, choices=[name for name, _, _ in AGENTS])
    sp.add_argument("--input", required=True, type=int, help="Prompt/input tokens.")
    sp.add_argument("--output", required=True, type=int, help="Completion/output tokens.")
    sp.add_argument("--cached", default=0, type=int, help="Cached input tokens included in --input.")
    sp.add_argument("--model", help="Model that served the agent.")
    sp.add_argument("--kind", required=True, choices=TOKEN_KINDS, help="reported (usage returned by the runtime/API) or estimated.")
    sp.add_argument("--note")

    sp = command("event", cmd_event, "Append a free-form event.")
    sp.add_argument("--level", default="info", choices=EVENT_LEVELS)
    sp.add_argument("--message", required=True)

    sp = command("final", cmd_final, "Record the final workflow result.")
    sp.add_argument("--status", required=True, choices=("PASS", "PASS WITH CONDITIONS", "BLOCKED"))
    sp.add_argument("--summary", required=True)
    sp.add_argument("--report", help="Path of the workflow report.")
    sp.add_argument("--commit", help="Remote commit hash created after G7 PASS.")
    sp.add_argument("--commit-host", help="Remote host alias where the commit was created.")

    command("show", cmd_show, "Print the current state.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.workspace is not None:
        args.workspace = args.workspace.expanduser().resolve()
    try:
        args.handler(args)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

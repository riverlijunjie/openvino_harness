#!/usr/bin/env python3
"""Ingest exact Claude Code token usage and USD cost into <workspace>/dashboard/usage.jsonl.

Sources (no estimation):
  - main thread:  ~/.claude/projects/<proj>/<session>.jsonl  -> assistant message.usage
  - subagents:    ~/.claude/projects/<proj>/<session>/subagents/agent-*.jsonl (+ .meta.json)
                  -> assistant message.usage (optionally only transcripts whose cwd contains --cwd-substr)
  - cross-check:  main thread `cost-state.totalCostUSD` (the runtime's own cost figure)

Each API call is counted once: streamed content blocks share message.id and repeat the same usage,
so usage is keyed by message.id.

USD = usage x list prices (PRICES below, from the claude-api skill pricing table). Cache writes are
1.25x (5m) and 2x (1h) of the base input price, cache reads 0.1x; the main-thread total is printed
next to the runtime's own cost-state totalCostUSD so the two can be compared. Models without a price
entry get cost_usd = null - they are never guessed. Update PRICES when list prices change.

Usage:
  usage_ingest.py --workspace <task dir> --session <session-id>           # dry run, prints summary
  usage_ingest.py --workspace <task dir> --session <session-id> --write   # rewrite usage.jsonl
                                       (old file moved to usage.legacy.jsonl, never deleted)
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

USAGE_FILE = "usage.jsonl"
MAIN_AGENT = "openvino-gpu-plugin-orchestrator"

# USD per million tokens. Source: claude-api skill, "Current Models" table (cached 2026-11-03).
# Haiku 5.5: prompts over 100K tokens are billed at the second tier.
PRICES = {
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "long_threshold": 100_000, "in_long": 0.50, "out_long": 2.50},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00},
    "claude-opus-5-5": {"in": 4.00, "out": 20.00},
}


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def local_iso(dt: datetime) -> str:
    return dt.astimezone().isoformat(timespec="seconds")  # local timezone of this machine


def call_cost(model: str, usage: dict) -> float | None:
    """Exact cost of one API call at list price; None when the model has no price entry."""
    price = PRICES.get(model)
    if price is None:
        return None
    cc = usage.get("cache_creation") or {}
    cw5 = cc.get("ephemeral_5m_input_tokens", 0) or 0
    cw1 = cc.get("ephemeral_1h_input_tokens", 0) or 0
    if not cc:
        cw5 = usage.get("cache_creation_input_tokens", 0) or 0
    fresh = usage.get("input_tokens", 0) or 0
    cread = usage.get("cache_read_input_tokens", 0) or 0
    out = usage.get("output_tokens", 0) or 0
    prompt = fresh + cread + cw5 + cw1
    base_in, base_out = price["in"], price["out"]
    if "long_threshold" in price and prompt > price["long_threshold"]:
        base_in, base_out = price["in_long"], price["out_long"]
    per_m = 1_000_000
    return (
        fresh * base_in
        + cw5 * base_in * 1.25
        + cw1 * base_in * 2.0
        + cread * base_in * 0.1
        + out * base_out
    ) / per_m


def read_jsonl(path: str):
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def collect_calls(path: str, since: datetime | None, until: datetime | None):
    """Return ({message_id: call}, cwd, first_user_text, cost_state_total, api_request_count).

    call = {ts, model, usage}. Later records with the same message.id replace earlier ones.
    """
    calls: dict[str, dict] = {}
    cwd = None
    first_user_text = ""
    cost_total = None
    requests = 0
    for rec in read_jsonl(path):
        cwd = cwd or rec.get("cwd")
        if rec.get("type") == "api-request":
            ts_req = parse_ts(rec["timestamp"])
            if not (since and ts_req < since or until and ts_req > until):
                requests += 1
        if rec.get("type") == "cost-state" and "totalCostUSD" in rec:
            cost_total = rec["totalCostUSD"]
        if rec.get("type") == "user" and not first_user_text:
            content = (rec.get("message") or {}).get("content")
            if isinstance(content, str):
                first_user_text = content
            elif isinstance(content, list):
                first_user_text = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        if rec.get("type") != "assistant":
            continue
        msg = rec.get("message") or {}
        usage = msg.get("usage")
        model = msg.get("model") or ""
        if not usage or not model or model.startswith("<"):
            continue
        ts = parse_ts(rec["timestamp"])
        if since and ts < since or until and ts > until:
            continue
        key = msg.get("id") or rec.get("uuid")
        if key in calls:
            # Streamed snapshots of one call carry partial usage (e.g. input_tokens 2 on an early
            # block); the final values are the per-field maximum across snapshots.
            calls[key]["usage"] = merge_usage(calls[key]["usage"], usage)
            calls[key]["ts"] = min(calls[key]["ts"], ts)
        else:
            calls[key] = {"ts": ts, "model": model, "usage": usage}
    return calls, cwd, first_user_text, cost_total, requests


def merge_usage(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge_usage(out[k], v)
        elif isinstance(v, (int, float)) and isinstance(out.get(k), (int, float)):
            out[k] = max(out[k], v)
        elif k not in out or out[k] in (None, 0):
            out[k] = v
    return out


def summarize(calls: dict) -> dict:
    """Aggregate calls into per-model token counts and cost."""
    agg = defaultdict(lambda: {"fresh": 0, "cache_read": 0, "cache_write": 0, "output": 0, "calls": 0, "cost": 0.0, "priced": True})
    for call in calls.values():
        u = call["usage"]
        cc = u.get("cache_creation") or {}
        cw = (cc.get("ephemeral_5m_input_tokens", 0) + cc.get("ephemeral_1h_input_tokens", 0)) if cc else (u.get("cache_creation_input_tokens", 0) or 0)
        a = agg[call["model"]]
        a["fresh"] += u.get("input_tokens", 0) or 0
        a["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
        a["cache_write"] += cw
        a["output"] += u.get("output_tokens", 0) or 0
        a["calls"] += 1
        cost = call_cost(call["model"], u)
        if cost is None:
            a["priced"] = False
        else:
            a["cost"] += cost
    return dict(agg)


def map_agent(first_text: str, started: dict[str, datetime], first_ts: datetime) -> str:
    """Map a subagent transcript to a harness agent key.

    1. the harness agent key named first in the subagent's first prompt, else
    2. the agent whose started_at is closest to the subagent's first record (within 120 s), else
    3. "unmapped:<first 40 chars of prompt>".
    """
    hits = sorted((first_text.find(k), k) for k in started if k and k in first_text)
    if hits:
        return hits[0][1]  # the role line names the agent first
    best, best_gap = None, timedelta(seconds=120)
    for key, when in started.items():
        if when is None:
            continue
        gap = abs(first_ts - when)
        if gap <= best_gap:
            best, best_gap = key, gap
    if best:
        return best
    return "unmapped:" + first_text.strip()[:40].replace("\n", " ")


def load_agents(workspace: Path) -> tuple[dict, dict]:
    state = json.loads((workspace / "dashboard" / "state.json").read_text(encoding="utf-8"))
    started = {}
    for key, agent in (state.get("agents") or {}).items():
        raw = agent.get("started_at")
        started[key] = parse_ts(raw) if raw else None
    return state, started


def find_session(projects_root: Path, session: str) -> tuple[Path, Path]:
    hits = glob.glob(str(projects_root / "*" / f"{session}.jsonl"))
    if len(hits) != 1:
        raise SystemExit(f"expected exactly one main transcript for session {session}, found {len(hits)}")
    main = Path(hits[0])
    return main, main.with_suffix("") / "subagents"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", required=True, type=Path, help="task dir containing dashboard/")
    ap.add_argument("--session", required=True, help="Claude Code session id (main transcript name)")
    ap.add_argument("--projects-root", type=Path, default=Path.home() / ".claude" / "projects")
    ap.add_argument("--cwd-substr", default="",
                    help="only count subagent transcripts whose cwd contains this substring (default: all in the time window)")
    ap.add_argument("--since", help="ISO time; default: state.task.created_at")
    ap.add_argument("--until", help="ISO time; default: state.updated_at")
    ap.add_argument("--write", action="store_true", help="write usage.jsonl (default: dry run)")
    args = ap.parse_args()

    state, started = load_agents(args.workspace)
    since = parse_ts(args.since or state["task"]["created_at"])
    until = parse_ts(args.until or state["updated_at"])
    main_path, sub_dir = find_session(args.projects_root, args.session)

    records = []
    main_calls, _, _, main_cost_state, main_reqs = collect_calls(str(main_path), since, until)
    if main_calls:
        first = min(c["ts"] for c in main_calls.values())
        agg = summarize(main_calls)
        records.append((first, MAIN_AGENT, agg, "main-thread", str(main_path.name), main_reqs, len(main_calls)))
    main_cost_check = sum(a["cost"] for a in summarize(main_calls).values()) if main_calls else 0.0

    skipped = []
    for jl in sorted(glob.glob(str(sub_dir / "agent-*.jsonl"))):
        calls, cwd, first_text, _, reqs = collect_calls(jl, since, until)
        if not calls:
            continue
        if args.cwd_substr and (not cwd or args.cwd_substr not in cwd):
            skipped.append(os.path.basename(jl))
            continue
        first_ts = min(c["ts"] for c in calls.values())
        key = map_agent(first_text, started, first_ts)
        records.append((first_ts, key, summarize(calls), "subagent", os.path.basename(jl), reqs, len(calls)))

    records.sort(key=lambda r: r[0])
    out_lines = []
    totals = {"input": 0, "output": 0, "cached": 0, "cache_write": 0, "total": 0, "cost": 0.0}
    unpriced = []
    for ts, agent, agg, kind, src, reqs, logged in records:
        for model, a in agg.items():
            prompt = a["fresh"] + a["cache_read"] + a["cache_write"]
            total = prompt + a["output"]
            cost = round(a["cost"], 6) if a["priced"] else None
            if cost is None:
                unpriced.append(model)
            totals["input"] += prompt
            totals["output"] += a["output"]
            totals["cached"] += a["cache_read"]
            totals["cache_write"] += a["cache_write"]
            totals["total"] += total
            totals["cost"] += cost or 0.0
            out_lines.append({
                "ts": local_iso(ts),
                "agent": agent,
                "model": model,
                "kind": "reported",
                "source": f"claude-transcript:{kind}",
                "session": args.session,
                "file": src,
                "calls": a["calls"],
                "api_requests": reqs,  # requests seen in the transcript (coverage check)
                "logged_calls": logged,  # distinct calls with usage (all models in this file)
                "input": prompt,
                "cached": a["cache_read"],
                "cache_write": a["cache_write"],
                "output": a["output"],
                "total": total,
                "cost_usd": cost,
                "cost_basis": "usage x list price" if cost is not None else "no price entry",
            })

    print(f"workspace: {args.workspace}")
    print(f"window: {local_iso(since)} .. {local_iso(until)}")
    coverage = [r for r in records if r[5] != r[6]]
    if coverage:
        print("COVERAGE GAP (api-request != logged calls):", [(r[1][:30], r[5], r[6]) for r in coverage])
    print(f"main thread: {len(main_calls)} API calls, derived cost ${main_cost_check:.6f}; "
          f"runtime cost-state totalCostUSD = {main_cost_state if main_cost_state is None else f'${main_cost_state:.6f}'}")
    print(f"subagent transcripts counted: {len(records) - (1 if main_calls else 0)}; skipped (other cwd / no calls in window): {len(skipped)}")
    print(f"records: {len(out_lines)}; total tokens {totals['total']:,}; cache_read {totals['cached']:,}; "
          f"cache_write {totals['cache_write']:,}; output {totals['output']:,}; cost ${totals['cost']:.4f}")
    unmapped = sorted({r["agent"] for r in out_lines if r["agent"].startswith("unmapped:")})
    if unmapped:
        print("UNMAPPED agents (fix by hand before --write):")
        for name in unmapped:
            print("  ", name)
    if unpriced:
        print("models without a price entry (cost null):", sorted(set(unpriced)))
    for r in out_lines:
        cost = f"${r['cost_usd']:.4f}" if r["cost_usd"] is not None else "n/a"
        print(f"  {r['ts']}  {r['agent'][:44]:44s} {r['model']:18s} calls={r['calls']:<4d} total={r['total']:>10,} out={r['output']:>8,} cost={cost}")

    if not args.write:
        print("\n(dry run; pass --write to replace usage.jsonl)")
        return 0
    dash = args.workspace / "dashboard"
    usage = dash / USAGE_FILE
    legacy = dash / "usage.legacy.jsonl"
    if usage.exists() and not legacy.exists():
        usage.rename(legacy)
        print(f"moved old usage.jsonl -> {legacy.name}")
    elif usage.exists():
        raise SystemExit(f"{legacy.name} already exists; move it aside first")
    with open(usage, "w", encoding="utf-8") as handle:
        for r in out_lines:
            handle.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(out_lines)} records to {usage}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

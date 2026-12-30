#!/usr/bin/env python3
"""Search, list, append and consistency-check harness memory (lessons learned) under ../memory."""

from __future__ import annotations

import argparse
import datetime
import difflib
import itertools
import re
import sys
from pathlib import Path

MEMORY_DIR = Path(__file__).resolve().parent.parent / "memory"
HEADING = re.compile(r"^### (L-[A-Z]+-\d+)\s+(.*)$")
CATEGORIES = {
    "PROC": "lessons-process.md",
    "REM": "lessons-remote.md",
    "PERF": "lessons-perf.md",
    "GPU": "lessons-gpu-plugin.md",
    "TEST": "lessons-testing.md",
}
# Status lines appended to an entry body by `confirm` and `supersede`.
CONFIRMED = "Confirmed:"
SUPERSEDED = "Superseded:"
SECRET = re.compile(
    r"(password|passwd|pwd|token|secret)\s*[:=]|\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)\d{1,3}(\.\d{1,3}){3}\b", re.I
)


def load() -> list[dict]:
    entries = []
    for path in sorted(MEMORY_DIR.glob("lessons-*.md")):
        current = None
        for line in path.read_text(encoding="utf-8").splitlines():
            match = HEADING.match(line)
            if match:
                current = {"id": match[1], "title": match[2], "file": path.name, "body": [], "tags": ""}
                entries.append(current)
            elif current is not None:
                if line.startswith("tags:"):
                    current["tags"] = line[5:].strip()
                current["body"].append(line)
    return entries


def tag_set(entry: dict) -> set[str]:
    return {t.strip().casefold() for t in entry["tags"].split(",") if t.strip()}


def is_active(entry: dict) -> bool:
    return not any(l.startswith(SUPERSEDED) for l in entry["body"])


def related(entry: dict, others: list[dict]) -> list[tuple[dict, set[str], float]]:
    """Active entries that share tags or have a similar title; candidates for duplicates/conflicts."""
    result = []
    tags = tag_set(entry)
    for other in others:
        if other is entry or other["id"] == entry["id"] or not is_active(other):
            continue
        shared = tags & tag_set(other)
        ratio = difflib.SequenceMatcher(None, entry["title"], other["title"]).ratio()
        if len(shared) >= 2 or ratio >= 0.6:
            result.append((other, shared, ratio))
    return result


def score(entry: dict, queries: list[str], tags: list[str]) -> int:
    text = "\n".join(entry["body"]).casefold()
    head = f"{entry['id']} {entry['title']} {entry['tags']}".casefold()
    tag_set = {t.strip().casefold() for t in entry["tags"].split(",")}
    if tags and not all(t.casefold() in tag_set for t in tags):
        return 0
    if not queries:
        return 1
    total = sum(3 * (q in head) + (q in text) for q in queries)
    return total


def cmd_search(args) -> int:
    queries = [q.casefold() for q in args.query]
    hits = sorted(
        ((score(e, queries, args.tag), e) for e in load()), key=lambda x: (-x[0], x[1]["id"])
    )
    hits = [(s, e) for s, e in hits if s > 0][: args.limit]
    for s, e in hits:
        stale = not is_active(e)
        confirmed = sum(l.startswith(CONFIRMED) for l in e["body"])
        flags = (" [superseded]" if stale else "") + (f" [confirmed x{confirmed}]" if confirmed else "")
        print(f"## {e['id']} {e['title']}  [{e['tags']}]{flags}  ({e['file']}, score {s})")
        if not args.brief:
            print("\n".join(l for l in e["body"] if l.strip() and not l.startswith("tags:")))
    print(f"-- {len(hits)} entr{'y' if len(hits) == 1 else 'ies'}", file=sys.stderr)
    return 0


def cmd_list(_args) -> int:
    for e in load():
        print(f"{e['id']:12} {e['title']}  [{e['tags']}]")
    cases = sorted((MEMORY_DIR / "cases").glob("*.md"))
    print("cases:", ", ".join(c.name for c in cases) or "(none)")
    return 0


def cmd_add(args) -> int:
    cat = args.category.upper()
    if cat not in CATEGORIES:
        print(f"error: category must be one of {sorted(CATEGORIES)}", file=sys.stderr)
        return 2
    text = " ".join([args.title, args.symptom, args.action, args.source])
    if SECRET.search(text):
        print("error: text looks like it contains a credential or IP address; remove it", file=sys.stderr)
        return 2
    path = MEMORY_DIR / CATEGORIES[cat]
    numbers = [int(e["id"].rsplit("-", 1)[1]) for e in load() if e["id"].startswith(f"L-{cat}-")]
    new_id = f"L-{cat}-{max(numbers, default=0) + 1:02d}"
    block = (
        f"\n### {new_id} {args.title}\ntags: {args.tags}\nSymptom: {args.symptom}\n"
        f"Action: {args.action}\nSource: {args.source}\n"
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(block)
    print(f"added {new_id} to {path.name}")
    entries = load()
    new_entry = next(e for e in entries if e["id"] == new_id)
    hits = related(new_entry, entries)
    if hits:
        print("review these related entries for duplication or contradiction (merge/update/supersede as needed):")
        for other, shared, _ratio in hits:
            print(f"  {other['id']} {other['title']}  shared tags: {', '.join(sorted(shared)) or '-'}")
    return 0


def cmd_check(_args) -> int:
    """Structural lint plus a list of entry pairs that must be reviewed manually for contradictions."""
    entries = load()
    errors = []
    by_id: dict[str, list[dict]] = {}
    for e in entries:
        by_id.setdefault(e["id"], []).append(e)
    for entry_id, group in by_id.items():
        if len(group) > 1:
            errors.append(f"{entry_id}: duplicate id in {', '.join(g['file'] for g in group)}")
    file_of = {v: k for k, v in CATEGORIES.items()}
    for e in entries:
        body = e["body"]
        if file_of.get(e["file"]) and not e["id"].startswith(f"L-{file_of[e['file']]}-"):
            errors.append(f"{e['id']}: category does not match file {e['file']}")
        if not e["tags"]:
            errors.append(f"{e['id']}: missing 'tags:' line")
        if not any(l.startswith(("Action:", "Fact:")) for l in body):
            errors.append(f"{e['id']}: missing 'Action:' or 'Fact:' line")
        if not any(l.startswith("Source:") for l in body):
            errors.append(f"{e['id']}: missing 'Source:' line")
        if SECRET.search("\n".join(body) + e["title"]):
            errors.append(f"{e['id']}: text looks like it contains a credential or IP address")
    active = [e for e in entries if is_active(e)]
    seen_titles: dict[str, str] = {}
    for e in active:
        key = re.sub(r"\s+", "", e["title"]).casefold()
        if key in seen_titles:
            errors.append(f"{e['id']}: same title as {seen_titles[key]}")
        seen_titles.setdefault(key, e["id"])
    pairs = []
    for a, b in itertools.combinations(active, 2):
        if any(other["id"] == b["id"] for other, _s, _r in related(a, [b])):
            shared = tag_set(a) & tag_set(b)
            pairs.append((a, b, shared))
    for line in errors:
        print(f"ERROR {line}")
    print(f"{len(entries)} entries ({len(active)} active), {len(errors)} error(s)")
    if pairs:
        print("possible conflicts/duplicates - read each pair and make sure they do not contradict each other:")
        for a, b, shared in pairs:
            print(f"  {a['id']} <-> {b['id']}  shared tags: {', '.join(sorted(shared)) or '-'}")
    return 1 if errors else 0


def _edit(entry_id: str, line: str) -> int:
    """Append a status line (e.g. 'Confirmed: ...') to the end of the entry body."""
    for path in sorted(MEMORY_DIR.glob("lessons-*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, text in enumerate(lines):
            if text.startswith(f"### {entry_id} "):
                end = index + 1
                while end < len(lines) and not lines[end].startswith("### "):
                    end += 1
                while end > index + 1 and not lines[end - 1].strip():
                    end -= 1
                lines.insert(end, line)
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                print(f"updated {entry_id} in {path.name}")
                return 0
    print(f"error: {entry_id} not found", file=sys.stderr)
    return 1


def cmd_confirm(args) -> int:
    if SECRET.search(args.task):
        print("error: task text looks sensitive", file=sys.stderr)
        return 2
    return _edit(args.id, f"{CONFIRMED} {datetime.date.today()} {args.task}")


def cmd_supersede(args) -> int:
    if SECRET.search(args.reason):
        print("error: reason text looks sensitive", file=sys.stderr)
        return 2
    by = f", replaced by {args.by}" if args.by else ""
    return _edit(args.id, f"{SUPERSEDED} {datetime.date.today()} {args.reason}{by} (ignored by search, kept as history)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search", help="keyword/tag search")
    s.add_argument("--query", action="append", default=[], help="repeatable, OR match")
    s.add_argument("--tag", action="append", default=[], help="repeatable, AND match")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--brief", action="store_true", help="titles only")
    s.set_defaults(func=cmd_search)
    sub.add_parser("list", help="list all lesson ids").set_defaults(func=cmd_list)
    a = sub.add_parser("add", help="append a lesson")
    a.add_argument("--category", required=True, help="PROC|REM|PERF|GPU|TEST")
    a.add_argument("--title", required=True)
    a.add_argument("--tags", required=True, help="comma separated")
    a.add_argument("--symptom", required=True)
    a.add_argument("--action", required=True)
    a.add_argument("--source", required=True)
    a.set_defaults(func=cmd_add)
    c = sub.add_parser("confirm", help="mark a lesson as re-validated by another task")
    c.add_argument("--id", required=True)
    c.add_argument("--task", required=True, help="task slug/summary that re-validated it")
    c.set_defaults(func=cmd_confirm)
    d = sub.add_parser("supersede", help="mark a lesson as outdated/refuted")
    d.add_argument("--id", required=True)
    d.add_argument("--reason", required=True)
    d.add_argument("--by", default="", help="id of the replacing lesson")
    d.set_defaults(func=cmd_supersede)
    sub.add_parser(
        "check", help="lint memory and list entry pairs to review for contradictions (exit 1 on errors)"
    ).set_defaults(func=cmd_check)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

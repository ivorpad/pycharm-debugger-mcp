#!/usr/bin/env python3
"""Read a bounded selection of Execution Lab events with their saved source lines."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--event", action="append", metavar="ID")
    selection.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    if args.offset < 0 or not 1 <= args.limit <= 50:
        parser.error("use a nonnegative offset and a limit between 1 and 50")
    try:
        bundle = json.loads(args.bundle.read_text(encoding="utf-8"))
        events = bundle["events"]
        sources = {s["id"]: s["code"].split("\n") for s in bundle["sources"]}
        next_offset = None
        if args.event:
            by_id = {e["id"]: e for e in events}
            selected = [by_id[event_id] for event_id in args.event]
        else:
            selected = events[args.offset:args.offset + args.limit]
            if args.offset + len(selected) < len(events):
                next_offset = args.offset + len(selected)
        result = []
        for event in selected:
            position = event.get("snapshot", {}).get("position") or {}
            lines = sources.get(position.get("sourceId"), [])
            line = position.get("line") or 0
            result.append({"event": event, "sourceLine": lines[line-1] if 0 < line <= len(lines) else None})
        print(json.dumps({"runId": bundle["run"]["id"], "total": len(events),
                          "nextOffset": next_offset, "observations": result}, ensure_ascii=False))
    except (KeyError, ValueError, AttributeError, OSError, TypeError) as error:
        parser.exit(1, f"Cannot read requested events: {error}\n")


if __name__ == "__main__":
    main()

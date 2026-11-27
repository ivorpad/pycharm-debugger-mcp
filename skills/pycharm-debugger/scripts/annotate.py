#!/usr/bin/env python3
"""Merge structured prose into a saved Execution Lab bundle using the OpenAPI schema."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile


SKILL_DIR = Path(__file__).resolve().parents[1]


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=unique_object, parse_constant=reject_constant)


def explanation_schema():
    document = read_json(SKILL_DIR / "references" / "openapi.json")
    return document["components"]["schemas"]["ExplanationSet"]


def validate_shape(value, schema, path="explanations"):
    """Validate the types, properties and constraints used by the canonical schema."""
    expected = schema["type"]
    if expected == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{path} must be an object")
        missing = set(schema["required"]) - value.keys()
        extra = value.keys() - schema["properties"].keys()
        if missing:
            raise ValueError(f"{path} is missing {', '.join(sorted(missing))}")
        if extra and schema.get("additionalProperties") is False:
            raise ValueError(f"{path} has unknown fields {', '.join(sorted(extra))}")
        for key, item in value.items():
            validate_shape(item, schema["properties"][key], f"{path}.{key}")
    elif expected == "array":
        if not isinstance(value, list):
            raise ValueError(f"{path} must be an array")
        if len(value) < schema.get("minItems", 0):
            raise ValueError(f"{path} needs at least {schema['minItems']} item(s)")
        for index, item in enumerate(value):
            validate_shape(item, schema["items"], f"{path}[{index}]")
    elif expected == "string":
        if not isinstance(value, str):
            raise ValueError(f"{path} must be a string")
        if not value.strip():
            raise ValueError(f"{path} must contain text")
    else:
        raise ValueError(f"Unsupported schema type {expected!r}")


def merge_explanations(bundle, notes):
    validate_shape(notes, explanation_schema())
    if not isinstance(bundle, dict) or bundle.get("schemaVersion") != "1.0":
        raise ValueError("Expected an Execution Lab protocol 1.0 bundle")
    run = bundle.get("run")
    if not isinstance(run, dict) or notes["runId"] != run.get("id"):
        raise ValueError("Explanation runId must match bundle.run.id exactly")
    events = bundle.get("events")
    if not isinstance(events, list):
        raise ValueError("bundle.events must be an array")
    event_ids = set()
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("id"), str):
            raise ValueError("Every recorded event needs a string ID")
        event_id = event["id"]
        if not event_id or event_id in event_ids:
            raise ValueError("Recorded event IDs must be nonempty and unique")
        event_ids.add(event_id)
    updates = {}
    for annotation in notes["annotations"]:
        event_id = annotation["eventId"]
        if event_id not in event_ids:
            raise ValueError(f"Unknown explanation event {event_id!r}")
        if event_id in updates:
            raise ValueError(f"Multiple explanations supplied for event {event_id!r}")
        evidence = annotation["evidenceIds"]
        if len(evidence) != len(set(evidence)):
            raise ValueError(f"Event {event_id!r} has duplicate evidence IDs")
        unknown = set(evidence) - event_ids
        if unknown:
            raise ValueError(f"Event {event_id!r} cites unknown evidence {sorted(unknown)!r}")
        updates[event_id] = {**annotation, "basis": "curated"}
    presentation = bundle.get("presentation", {})
    if not isinstance(presentation, dict):
        raise ValueError("bundle.presentation must be an object")
    existing = presentation.get("annotations", [])
    if not isinstance(existing, list):
        raise ValueError("bundle.presentation.annotations must be an array")
    merged = []
    replaced = set()
    for annotation in existing:
        if not isinstance(annotation, dict) or not isinstance(annotation.get("eventId"), str):
            raise ValueError("Existing annotations need string eventId fields")
        event_id = annotation["eventId"]
        if event_id in updates:
            if event_id not in replaced:
                merged.append(updates[event_id])
                replaced.add(event_id)
        else:
            merged.append(annotation)
    merged.extend(annotation for event_id, annotation in updates.items() if event_id not in replaced)
    return {**bundle, "presentation": {**presentation, "annotations": merged}}


def write_new_json(path, value):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Output already exists: {path}")
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".annotation-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", action="store_true", help="Print the Responses API text.format object")
    parser.add_argument("bundle", nargs="?", type=Path)
    parser.add_argument("notes", nargs="?", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    args = parser.parse_args()
    paths = [args.bundle, args.notes, args.output]
    if args.format:
        if any(paths):
            parser.error("--format takes no file arguments")
        print(json.dumps({"type": "json_schema", "name": "playback_explanations", "strict": True,
                          "schema": explanation_schema()}, indent=2))
        return
    if not all(paths):
        parser.error("provide BUNDLE NOTES OUTPUT.json, or --format")
    result = merge_explanations(read_json(args.bundle), read_json(args.notes))
    write_new_json(args.output, result)
    print(f"Saved {len(result['presentation']['annotations'])} explanations to {args.output}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"annotate: {error}", file=sys.stderr)
        sys.exit(1)

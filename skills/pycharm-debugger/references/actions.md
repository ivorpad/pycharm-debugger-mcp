# Debugger actions

Resolve input paths against the user’s project. The scripts linked here are relative to this reference file in the installed skill. Preserve spaces in quoted paths and configuration names. Treat a trailing question as one piece of text. If a required target is missing, use an unambiguous target already identified by the user, or ask which one they mean.

## Record

Use the [capture guide](pycharm.md) and the connected PyCharm project. Pass the script path as `filePath` or the exact saved configuration name as `configurationName` to `debugger_playback` with `action=record`. Issue one launch. Keep its returned `runId` while checking completion with `action=read`. If a breakpoint holds the run, inspect the session and tell the user where it paused. On completion, export that run with `action=export`. Return its event count, run ID and links to the viewer and bundles. Report the observed cause if capture ends incomplete.

## Replay

For an exported HTML file, open that file in the local viewer. For a bundle, use [render.py](../scripts/render.py) with the supplied JSON file and a new output HTML path, then open the result. For a PyCharm run ID, call `debugger_playback` with `action=open` and that ID in its project. Playback uses the saved source and events and works even if the project files have changed. Return the viewer path. Replaying a bundle requires no IDE connection or new debug session.

## Explain

Use the supplied bundle and question. If the user gives only the bundle, focus on decisions, state changes and results that explain its outcome. Follow the [annotation workflow](../SKILL.md#explain-a-recording) to inspect observations, write a structured note batch, merge it into a new JSON file and render the annotated HTML. Use event IDs from that run for both the anchors and the citations. Give the user the answer in plain English with the relevant event numbers and link to the new viewer and annotated bundle. Explain only as far as the recording supports.

## Setup

Start with the installed tool catalog. When connected, use `debugger_setup {}` for discovery and `debugger_configurations` to inspect available targets. For a reported session problem, check `debugger_status`. Use the [setup guide](pycharm.md) for the IDE endpoint, interpreter and debugger backend, and its Argument Origin section when the symptom is “No recording for this run.” Report what you verified, what the IDE did not expose and the specific next action. Running setup alone requests a check. Launch or change settings only when the user asks for that action.

## Compare

Read both exact event IDs in the requested order from the same bundle with [read_events.py](../scripts/read_events.py):

```sh
python3 read_events.py "$BUNDLE" --event "$FIRST_ID" --event "$SECOND_ID"
```

Identify each observation by event ID, file, line and phase when available. Compare values by binding name and scope within the same frame invocation and thread. Across frames, describe the call or return relationship if the evidence establishes one. Label an absent binding as uncaptured at that observation. If either event has no snapshot, compare the event payloads that exist. When a requested ID is missing, identify it so the user can choose a recorded event.

Lead with the difference that answers the question. Cite both IDs, and inspect intermediate events if you need to explain how a change happened. A displayed value at a `before` line precedes that line’s execution. This comparison reads the saved bundle without changing it.

## DAP

For `dap` or `dab`, follow [live DAP setup and breakpoint verification](dap.md).

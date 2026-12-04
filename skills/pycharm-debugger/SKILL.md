---
name: pycharm-debugger
description: Debug Python in PyCharm with automatic DAP checks and setup. Record and inspect local execution, troubleshoot missing pydevd recordings, and explain saved Execution Lab runs.
---

# PyCharm Debugger

When the user asks to debug Python live, run the [DAP workflow](references/dap.md) automatically. “Debug orders.py” or “stop at orders.py:3 and inspect quantity” is enough. First read `debugger_status` and `debugger_configurations` for the open project. Reuse the matching session, wait for an attach in progress, or use the saved configuration. If setup is missing, check the runner and target environment, configure what is needed, and continue through the requested debugging action. The explicit `dap` action follows the same workflow.

For one action, use the connected debugger tool directly. For several calls, write a [JavaScript debugger program](references/programs.md) that uses the selected project, server and session. Choose tools, guards and a stopping condition for this request. Await each call and inspect its result locally before deciding whether to continue.

When the user wants to watch the stepper, choose the fewest stops that explain the behavior. At each confirmed pause, collect the requested values first. Allow about one second before the next visible step as a starting pace, and leave the frame paused when the user needs to inspect it or make a decision.

When the user delegates an investigation, choose what to capture before advancing: console output for prints and tracebacks, debugger reads for selected values, or a playback recording for execution history. Run without added delay until the question is answered, the search limit is reached, or an unexpected result needs judgment. If the user wants to watch and collect output, keep capture active throughout and pace the visible steps at the chosen checkpoints.

For a saved execution, use the supplied bundle. For a request to record a new run, capture argument provenance or use a specifically requested backend, follow the [capture and setup guide](references/pycharm.md).

For a standalone invocation beginning with `help`, use the rest of the message as the question and answer using [debugger prompt help](references/help.md). With an empty question, offer its starting prompts. A help request only calls for guidance.

When a standalone invocation starts with `record`, `replay`, `explain`, `setup` or `compare`, use the matching [action](references/actions.md) and pass the rest of the user’s message to it.

## Explain a recording

1. Inspect the relevant events and their captured source. To read a saved bundle locally, run `python3 scripts/read_events.py bundle.json --event 194 --event 195` with IDs from that run, or page with `--offset 0 --limit 20`. Commands here use paths relative to the skill folder. Use absolute paths for the user’s files.
2. Pick moments that answer the user's question. Explain the code in ordinary language and attach each claim to the events that support it. A line marked `before` shows the state on entry to the line. Check the next relevant observation before claiming the line changed a value. [Writing notes and using Structured Outputs](references/explanations.md)
3. Write a JSON object matching the [OpenAPI output contract](references/openapi.json). Give it the observed run ID. Make a new annotated bundle and a full playback page:

   ```sh
   python3 scripts/annotate.py bundle.json notes.json annotated.json
   python3 scripts/render.py annotated.json execution_lab.html
   ```

   To add a note inside PyCharm itself, use the MCP `explain` action. The exported JSON route supports citations to multiple events.
4. Return the HTML and its annotated bundle. A selected event’s prose appears above its source when **Show explanations** is checked. Use the toggle for a same-step comparison. For a separate evidence-only artifact, start from the plugin’s matching `evidence-only.json` and render that file too.

The [full viewer template](templates/execution_lab.html) keeps the timeline, source tabs, state, context, object previews and evidence. Its renderer fetches a pinned Handlebars browser build from the CDN on first use and embeds the verified bytes. The resulting page opens from disk. Building uses Python 3 and Node for the viewer’s own validation code. There is no npm install. See `python3 scripts/render.py --help` for cache and offline build options.

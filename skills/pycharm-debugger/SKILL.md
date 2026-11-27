---
name: pycharm-debugger
description: Reuse or set up live Python DAP sessions, record and inspect local Python execution with PyCharm Debugger MCP, troubleshoot missing pydevd recordings, and turn Execution Lab bundles into full offline playback with evidence-linked plain-English explanations.
---

# PyCharm Debugger

Start with the artifact the user has. A saved Execution Lab bundle contains the observed run. Use it directly when the question concerns that run. When a new run or live pause is needed, use the open PyCharm project and its installed debugger tools. [Capture, setup and live inspection](references/pycharm.md)

For a standalone invocation beginning with `help`, use the rest of the message as the question and answer using [debugger prompt help](references/help.md). With an empty question, offer its starting prompts. A help request only calls for guidance.

When a standalone invocation starts with `record`, `replay`, `explain`, `setup` or `compare`, use the matching [action](references/actions.md) and pass the rest of the user’s message to it.

For live DAP debugging, including `dap` and its `dab` alias, check for a matching running or paused session first. Use the [DAP workflow](references/dap.md) to reuse it, attach through saved settings or prepare a fresh target.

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

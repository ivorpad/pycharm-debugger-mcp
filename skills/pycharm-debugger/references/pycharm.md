# PyCharm recording and inspection

For live tools, install the included [Debugger MCP 0.1.13 plugin ZIP](../assets/pycharm-debugger-mcp-0.1.13.zip) using **Settings → Plugins → Install Plugin from Disk**. Enable the bundled MCP Server in PyCharm and connect the MCP client to that IDE. This extension targets the PyCharm 2026.2.2 and 2026.3.0.1 debugger tool interfaces. Check the connected tool catalog for the operations actually available.

In Settings, search for **MCP Server**, enable it and copy the endpoint shown by this PyCharm instance into your MCP client. For a local HTTP endpoint, you can check the catalog with `mcporter list --http-url "$PYCHARM_MCP_URL" --allow-http --schema` after setting `PYCHARM_MCP_URL` to that URL. Look for `debugger_playback`.

## Capture the whole run

Use a local Python script in the open project. Pick local, GIL-enabled CPython 3.12–3.15 in the script configuration’s interpreter settings. In PyCharm 2026.3, if **All Interpreters** lists the executable but the project still has no interpreter, open **Project Structure** and assign that interpreter to the project. To select the backend for ordinary Debug launches, search Settings for **Python Debugger** and choose **pydevd**. The interpreter picker selects the Python executable.

Call `debugger_playback` with the arguments below. Where the client needs a project context, supply the open project’s absolute `projectPath`.

| Action | Arguments |
| --- | --- |
| Start playback capture | `{"action":"record","filePath":"main.py"}` or supply `configurationName` in place of `filePath` |
| Read the finished run | `{"action":"read","runId":"<returned UUID>","offset":0,"limit":20}` |
| Attach prose in the IDE | `{"action":"explain","runId":"<returned UUID>","eventId":12,"text":"<plain-English note>"}` |
| Open in PyCharm | `{"action":"open","runId":"<returned UUID>"}` |
| Export the full viewer | `{"action":"export","runId":"<returned UUID>"}` |

Keep the returned run ID. If a read says `pending`, inspect `debugger_status` and the Debug console. A breakpoint may be waiting for Resume. Once the script exits, read again and page with `nextOffset` until it is null or the evidence you need has been read. The maximum page size is 50. An `incomplete` result needs the reported termination or startup cause addressed before a fresh run. The IDE equivalent is **Run → Record Execution Playback**, then **Run → Export Playback to Execution Lab** from the playback tab. Export returns `bundlePath`, `evidenceOnlyPath` and `htmlPath`.

## Live pauses and missing recordings

For a live DAP request, start with the [session and configuration checks](dap.md). Use `debugger_setup {}` to discover local targets, `debugger_configurations` to check existing configurations, and `debugger_status` and `debugger_stack` to inspect a pause. Use the connected tool’s schema for stepping, watches or evaluation. Those actions affect the live session. Stepping through an exported recording reads saved events.

**“No recording for this run” in Argument Origin** refers to a separate capture mode. If the user wants argument provenance, enable the Argument Origin plugin (0.4.5 or later) and use `debugger_setup` with `{"mode":"record","filePath":"main.py"}` for a fresh local Debug launch. In the Argument Origin pane, **Check recording setup** diagnoses the selected configuration and **Restart with recording** applies the fixes to a launch copy. For an ordinary Debug configuration, clear an explicit `ARG_ORIGIN_RECORD=0` in **Run → Edit Configurations → Environment variables** for that configuration. Select the supported interpreter and pydevd backend as above. A Python Debug Server attach or DAP session does not produce this local provenance recording.

Full playback observes project code in the launched process. Bounded displays, partial stacks, redactions and gaps are part of the evidence. Mention a limitation where it changes the answer.

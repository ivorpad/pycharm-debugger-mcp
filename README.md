# Debugger MCP Extension for PyCharm

Launch and control PyCharm debug sessions through JetBrains' built-in MCP server. An MCP client can start a project file, launch a saved Debug configuration, or configure a Python Debug Server for a process running in a container.

It drives the same `XDebugSession` the UI drives. Breakpoints appear in the gutter, Watches appear
in the Watches panel, and a step taken over MCP moves the editor the same way clicking Step Over
does. There is no separate debug adapter and no desktop automation.

## Agent commands

Install the agent plugin once to use its debugger commands. In **Claude Code**:

```text
/plugin marketplace add ivorpad/pycharm-debugger-mcp
/plugin install pycharm-debugger@pycharm-debugger-tools
/reload-plugins
/pycharm-debugger:help How do I record "Checkout smoke" and explain why a payment was retried?
```

For **Codex**, install from the terminal:

```sh
codex plugin marketplace add ivorpad/pycharm-debugger-mcp
codex plugin add pycharm-debugger@pycharm-debugger-tools
```

Then enter this in a new Codex conversation:

```text
$pycharm-debugger:help How do I replay yesterday’s bundle.json without running checkout again?
```

Everything after `help` is one question. Omit it for example prompts, or include a script path, saved configuration name or recording. Help returns a prompt you can use when you’re ready to run the task. With the standalone skill archive, use `$pycharm-debugger help` followed by the same question.

With the debugger skill invoked, ask “Debug orders.py and stop at line 3.” The skill checks the live sessions and saved DAP configurations first, then sets up anything missing and verifies the pause.

| Claude Code example | Result |
| --- | --- |
| `/pycharm-debugger:record "Checkout smoke"` | Run that saved configuration once and export its playback. A script path also works. |
| `/pycharm-debugger:replay "reports/checkout run.json"` | Open the saved execution for stepping. |
| `/pycharm-debugger:explain bundle.json Why did the retry succeed?` | Answer the question and add cited notes above the relevant source. |
| `/pycharm-debugger:setup No recording for this run` | Check the IDE connection and recording setup. |
| `/pycharm-debugger:dap orders.py stop at orders.py:3` | Reuse the matching DAP session or attach with its saved settings. For a fresh target, set up debugpy and verify the pause. |
| `/pycharm-debugger:compare bundle.json 195 251` | Compare the two saved events. You can append a question to focus the comparison. |

In Codex, use the same commands with a leading `$`, for example `$pycharm-debugger:compare bundle.json 195 251`. With the standalone archive, put a space between the skill and the action, as in `$pycharm-debugger compare bundle.json 195 251`.

## Distributable agent skill

Download [pycharm-debugger.skill](dist/pycharm-debugger.skill) or copy the [skill directory](skills/pycharm-debugger) into your agent’s skills folder. The archive is a ZIP containing the same directory. It includes the PyCharm plugin ZIP, full playback viewer template, OpenAPI explanation schema, and scripts to annotate and render a recording. Open the plugin ZIP through PyCharm’s **Install Plugin from Disk** when you need live debugging.

To rebuild the archive from a checkout, run `python3 scripts/package_skill.py`. To try the renderer with recorded data, run:

```sh
python3 skills/pycharm-debugger/scripts/render.py tests/skill/payment-retry.json payment-retry.html
```

Rendering uses Python 3 and Node.js. The first build fetches the pinned Handlebars browser library from its CDN and verifies its SHA-256. The resulting HTML opens offline.

## Requirements

- PyCharm with the bundled debugger and MCP APIs. The extension handles the tool descriptor formats in 2026.2.2 and 2026.3.0.1.
- The bundled **MCP Server** plugin (`com.intellij.mcpServer`) enabled, with its server running.
- For local Python files, configure the project or module interpreter in PyCharm. For incoming pydevd connections, the IDE must offer **Python Debug Server** in **Run → Edit Configurations**.

## Repository layout

```
src/main/java/local/pycharmdebugger/DebuggerToolsProvider.java   debugger tools
src/main/resources/META-INF/plugin.xml                           plugin descriptor
build.gradle.kts  settings.gradle.kts  gradle/  gradlew          Gradle build
dist/pycharm-debugger-mcp-0.1.14.zip                              installable plugin
```

Tool and parameter descriptions are in English. Code comments and error messages are still in Spanish.

## Building

Needs JDK 25, not 21: PyCharm 2026.3 ships Java 25 class files and javac refuses to read them on
an older release. The wrapper and the foojay toolchain resolver fetch Gradle and the JDK if they
are missing, and the first build pulls down PyCharm 2026.3.0.1, a bit over a gigabyte. After that a
build is about ten seconds.

```sh
./gradlew buildPlugin
```

The build writes the installable ZIP to `dist/`. To compile against a local PyCharm 2026.3.0.1 installation on macOS, pass `-PpycharmPath=/Applications/PyCharm.app`.

## Install

Open **Settings → Plugins → ⚙ → Install Plugin from Disk…** and select [pycharm-debugger-mcp-0.1.14.zip](dist/pycharm-debugger-mcp-0.1.14.zip). Enable the bundled MCP Server and restart PyCharm if prompted.

Search Settings for **MCP Server**, enable the server and copy its endpoint into your MCP client. Confirm the catalog lists `debugger_playback`. The [capture guide](skills/pycharm-debugger/references/pycharm.md) covers checking the endpoint with mcporter and assigning the project interpreter.

## Quick start

Call `debugger_setup` with `{}` if your MCP client supplies the project context. For a standalone client, pass the absolute path to the open PyCharm project. From the project root, with a configured mcporter alias named `pycharm`, run:

```sh
mcporter call pycharm.debugger_setup "projectPath=$PWD"
```

Pick a returned `tool` and pass its `arguments` unchanged. The arguments include the project path. If you know what to run, go straight there:

| Goal | Arguments to `debugger_setup` |
| --- | --- |
| Record a local file with Argument Origin 0.4.5 or later | `{"mode":"record","filePath":"src/main.py"}` |
| Debug a local file with its PyCharm interpreter | `{"filePath":"src/main.py"}` |
| Attach to debugpy listening on a local or published container port | `{"mode":"dap","port":5678,"installRunner":true}` |
| Start the project's existing pydevd server | `{"mode":"pydevd"}` |
| Create and launch a server for a Docker Desktop container | `{"mode":"pydevd","host":"host.docker.internal","remoteRoot":"/app","port":5679}` |

For a new server, supply the IDE hostname as seen from the target and the target directory matching the project root. The port defaults to 5678. With several saved servers, setup returns a choice. With a running match, it returns the existing session. If settings differ, it shows the current settings and an explicit update call.

After server startup, run your prepared launcher in the target. If you need to prepare one, follow the returned `clientSetup` call for the matching client package, installation commands and a Python snippet using your endpoint. Follow `next` for the IDE session status. If startup is slow or a call times out, the returned status call checks progress without launching a second process.

### Attach to a DAP target

Use the [DAP agent workflow](skills/pycharm-debugger/references/dap.md) for setup and verified attachment, including pyenv selection and existing container endpoints. For direct MCP use, follow the steps below.

Start the target with its own Python interpreter. For example, run `python -m debugpy --listen 127.0.0.1:5678 --wait-for-client main.py` for a local script. If that interpreter lacks debugpy, install the `debugpy` package in the target environment.

Call `debugger_setup` with `{"mode":"dap","port":5678}`. PyCharm creates an **Attach to DAP** configuration and connects to the target. For a container, use the endpoint published to the IDE and set `remoteRoot` to the container directory corresponding to the project root. The host defaults to `127.0.0.1`. Add `"start":false` to save the configuration before the target is listening. The response includes the launch call.

PyCharm builds 262.10315.174 and 263.7307.329 both ship **Python DAP Debugger** as an essential plugin. On an installation where the runner is missing, follow the returned call with `installRunner:true` to enable the installed plugin or request the JetBrains plugin installer. Complete any IDE installation or restart prompt, then repeat setup to check availability.

## Tools

Every tool takes an optional `projectPath` (absolute path of an open project). Omit it and the call
uses whichever project the MCP server is serving. Session tools take an optional `sessionId`; omit
it when exactly one session is active, and the plugin resolves it. With two or more sessions open
an omitted `sessionId` is an error rather than a guess.

| Tool | Required | Does |
| --- | --- | --- |
| `debugger_setup` | | Discovers targets, launches a file or configuration, or sets up a pydevd server and returns the next call |
| `debugger_configurations` | | Lists project configurations, Debug runner availability, pydevd settings and the last MCP launch outcome |
| `debugger_configure_pydevd` | `configurationName`, `port` on creation | Creates or updates a native Python Debug Server with optional `host` and `sourceMappings` |
| `debugger_launch` | `configurationName` or `filePath` | Launches with the Debug executor. A project file can include a 1-based `line` to select a runnable target |
| `debugger_status` | — | Sessions, current position, Watches, breakpoints, `breakpointsMuted` |
| `debugger_control` | `action` | Step, resume, pause, stop, or restart a session |
| `debugger_stack` | — | Up to 20 frames of the selected thread, positions only, no variable evaluation |
| `debugger_evaluate` | `expression` | Evaluates in the selected paused frame |
| `debugger_breakpoint` | `action`, `filePath`, `line` | Adds or removes a line breakpoint, with an optional `condition` |
| `debugger_watch` | `action` | `add` / `remove` / `list` against the real Watches panel |
| `debugger_playback` | `action` | Records a local script, reads its observed steps, attaches English explanations, or opens playback in the IDE |
| `debugger_origin` | `name`, `action` | Recorded local pydevd sessions only. Monitors changes or reads origin and history |

`debugger_configurations`, `debugger_status` and `debugger_stack` are annotated read-only. The other tools are annotated
destructive, because they change shared IDE state or run code in the debuggee.

### Start a container session with pydevd

If the project already has a Python Debug Server configuration, call `debugger_launch` with its exact name. This uses the IDE's Debug executor without UI automation.

```json
{"configurationName":"Container pydevd","executor":"Debug"}
```

For a new project, call `debugger_configure_pydevd` first. This example maps the project root on the current machine to `/app` in a Docker Desktop container. Use the port and source directory from your container launcher and a hostname the container can reach.

```json
{
  "configurationName": "Container pydevd",
  "backend": "pydevd",
  "host": "host.docker.internal",
  "port": 5679,
  "sourceMappings": [{"localRoot": ".", "remoteRoot": "/app"}]
}
```

Launch the configuration, then run your prepared pydevd client in the container. The container needs a PyCharm-compatible pydevd client. The host field supplies the IDE address for that client. PyCharm opens the listening socket. A `started` result confirms IDE startup. A breakpoint hit confirms the client connected and the mapped source can be debugged. If startup returns `starting`, look up `lastLaunch` with `debugger_configurations` before retrying.

Calling the configuration tool again updates only the supplied fields. Pass `"sourceMappings":[]` to clear the mappings. If `pydevdServerAvailable` is false, check that the Python plugin is enabled and the IDE edition includes Python Debug Server.

Use `debugger_status` to get the session ID. Call `debugger_control` with `{"action":"stop","sessionId":"…"}` to release the session or `{"action":"restart","sessionId":"…"}` to relaunch the IDE configuration. For a server restart, reconnect the container client.

### Start a local file

Call `debugger_launch` with `{"filePath":"src/main.py"}`, even if the project has no saved run configuration. PyCharm chooses the run configuration and interpreter for that file. Select the intended virtualenv, Poetry or uv interpreter in the project first. The MCP tool does not invoke a package manager or install a runner.

### Things worth knowing before you call them

**Lines are 1-based**, on the way in and on the way out, matching what the editor shows. A line
outside the file is rejected rather than clamped.

**Step, resume and pause wait for a debugger event.** The tool installs a session listener, issues the action, and blocks until
the session pauses again, terminates, or `timeoutMs` expires (1–30000, default 10000). The result
carries `outcome` (`paused`, `stopped`, `timeout`, `already_paused`, `requested`), `positionBefore`,
`position` and `frameReady`. A `timeout` does not cancel anything: the step may still be running.
Call `debugger_status` before sending another control, or you will queue a second resume onto a
process that was about to stop anyway. The MCP call itself waits `timeoutMs + 1000`, so keep your
client's own timeout comfortably above that.

**`filePath` may be relative.** An absolute path is used as-is; anything else resolves against the
project's base path.

**`condition` is three-valued on `add`.** Omitted keeps the existing condition, an empty string
clears it, and a non-empty string replaces it. Adding a breakpoint that already exists enables it
instead of duplicating it. If a line has several breakpoints, or the IDE cannot pick a single
breakpoint type for it, the call fails and asks you to resolve it in the UI.

**`debugger_evaluate` returns the debugger's preview**, not `repr()`. The response has `value`
(truncated at 4096 characters, with `truncated` telling you whether it was), `type`, `hasChildren`,
and `representation: "debugger preview"` as a reminder of which rendering you are reading. The
expression runs in the debuggee, so it can have side effects.

**Watches need an initialised debug tab.** The plugin reaches the panel through
`XDebugSessionTab.getWatchesView()`; until the session has drawn its tab, `watchesAvailable` is
false and `debugger_watch` fails. A Watch added here is a real Watch, re-evaluated by the debugger
at every pause and visible to whoever is sitting in front of the IDE. `add` is idempotent: an
expression already in the panel is left alone rather than duplicated.

### Execution playback

Select a Python script configuration in PyCharm and choose **Run → Record Execution Playback**. The plugin runs a copy of that configuration with pydevd and opens the recording in an editor tab when the process exits. Breakpoints still work. Resume to let the script finish. Playback requires a local, GIL-enabled CPython 3.12–3.15 interpreter.

Use **Next**, **Previous**, the slider or the arrow keys to move through every recorded event. Select a local name to see its observed values during that call. The two value columns show the preview at the selected step and at the next event in the same invocation. A caller’s interval can include work performed by its callees.

With MCP, call `debugger_playback` with these arguments, substituting your script and the returned run ID.

| Action | Arguments |
| --- | --- |
| Record the script | `{"action":"record","filePath":"main.py"}` |
| Read events and source lines | `{"action":"read","runId":"…","offset":0,"limit":20}` |
| Attach an explanation to an observed event | `{"action":"explain","runId":"…","eventId":12,"text":"The caller received the receipt saved by the first payment attempt."}` |
| Open the latest annotated playback in PyCharm | `{"action":"open","runId":"…"}` |
| Export both Execution Lab bundles and the offline viewer | `{"action":"export","runId":"…"}` |

For a saved configuration, use `configurationName` in place of `filePath`. Follow `nextOffset` to read further pages. The viewer includes English descriptions derived from the recorded events. An MCP client can supply its own prose after reading the evidence. Clear **Show explanations** to inspect the same event, source and values without commentary.

With the playback tab selected, **Run → Export Playback to Execution Lab** opens the exported viewer. Pick an **Explained step** and toggle **Show explanations** to compare the same event with and without its note. MCP returns `bundlePath`, `evidenceOnlyPath`, and `htmlPath`. Each export saves a new copy. The two protocol 1.0 JSON files contain identical run, source and event data. The evidence-only file has an empty annotation list. Exports of older recordings reconstruct source text from the saved lines and identify that limitation in the bundle.

The recorder observes Python code under the project root in the launched process, including repeated lines, calls, returns, yields and exception unwinding. It captures source text from disk on first observation of a file. Native code and child processes are outside the recording. String and collection previews are bounded. Custom objects are opaque, with ordinary instance fields shown for `self`. `ARG_ORIGIN_VALUES=redacted` hides value previews. The HTML includes source code. A forced kill can leave an unfinished recording.

The `htmlPath` returned by MCP points to a standalone, offline page in PyCharm’s system directory. Each run has its own folder. Copy the HTML to keep it across IDE cache cleanup. Stepping through a saved run never executes the script again.

### Argument Origin

The `debugger_origin` tool is registered only when the Argument Origin plugin is enabled. Install Argument Origin 0.4.5 or later. Pass `mode=record` and the script’s `filePath` or saved `configurationName` to `debugger_setup`. Setup checks the local interpreter for GIL-enabled CPython 3.12–3.15 and uses pydevd for this launch. For ordinary Debug launches, open PyCharm Settings, search for **Python Debugger**, and select **pydevd**. DAP/debugpy and Python Debug Server attach sessions do not record provenance. In a paused frame, call `debugger_origin` with the local `name` and `action=watch_once`, then resume using `debugger_control`. The monitor disarms after the first change. Call `watch_status` after pausing to inspect `armed` and `last_hit`, or `unwatch` to cancel. Another breakpoint may pause first. One frame can monitor one local at a time, and its monitor ends when the frame exits.

Use `action=trace` or `action=history` for recorded events. Results are paged using `offset` and `limit` (1–50, default 20), with `total` and `nextOffset` in the response. Set `detail=true` to retrieve full event information for a page. For history, `changesOnly=true` omits equal assignments and initial arguments. Each history row has an `eventId`, assignment location and recognized producer. Pass that ID to `action=trace` to expand that retained assignment’s producer chain. Events may expire. The recorder’s retention and redaction settings apply.

For a sequence of debugger actions, an agent can write a [JavaScript debugger program](skills/pycharm-debugger/references/programs.md) that branches on local MCP results and saves each original response to disk.

## Example

Using [mcporter](https://github.com/steipete/mcporter) against a configured server alias:

```sh
server='pycharm'
project='/absolute/path/to/project'

mcporter call "$server.debugger_status" "projectPath=$project" --output json --no-oauth

mcporter call "$server.debugger_breakpoint" "projectPath=$project" \
  action=add "filePath=$project/app/pipeline.py" line=142 \
  'condition=item.get("id") == "target-id"' --output json --no-oauth

mcporter call "$server.debugger_control" "projectPath=$project" \
  action=resume timeoutMs=10000 --timeout 15000 --output json --no-oauth

# only once the previous call reported outcome=paused and frameReady=true
mcporter call "$server.debugger_evaluate" "projectPath=$project" \
  'expression=("children" in item, len(item.get("children") or []))' \
  --timeout 15000 --output json --no-oauth
```

Pass expressions as a single quoted argument, or as JSON via `--args`. Never build them by
interpolating shell text.

## Limitations

- **Internal APIs.** `XDebugSessionImpl`, `XWatchesViewImpl`, `WatchesRootNode` and
  `XValuePresentationUtil` are implementation classes, not platform API. The session id comes from
  `XDebugSessionImpl.getId()`, so a remote or split-mode session that is not a local
  `XDebugSessionImpl` is rejected outright.
- **Spanish error messages.** Tool and parameter descriptions are in English, but error messages
  returned by the tools are still Spanish, and MCP clients show them to the model as-is.
- **No disable, no mute, no exception breakpoints.** `debugger_breakpoint` only adds and removes
  line breakpoints. `debugger_status` reports `breakpointsMuted` but nothing toggles it.
- **Shared state.** Everything here mutates the IDE a person may be using. Record the breakpoints,
  conditions and Watches you found before changing them, and put them back afterwards.

## License

MIT. See [LICENSE](LICENSE).

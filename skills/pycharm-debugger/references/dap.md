# Debug with DAP in PyCharm

Use this workflow for live Python debugging, whether the user asks in plain language or invokes `:dap`. Preserve the requested target, arguments, working directory and source mapping. Keep the same project path on every MCP call. For a missing connection, follow the [MCP connection guide](pycharm.md).

## Find the target before changing anything

Read `debugger_status` and `debugger_configurations` in the open project. Join each live session's `configurationName` to a configuration with type ID `PythonDapAttachConfiguration`. Its `dap.address` and `dap.sourceMappings` describe the saved attach settings. A saved endpoint alone does not tell you which script is listening there.

Match the user's configuration name, known target process and endpoint, or the verified target from the current debugging task. For local targets created by this workflow, use a stable configuration name such as `DAP: src/orders.py`, relative to the project. Distinguish invocations with different arguments, environments or working directories when they matter. If multiple targets fit, ask which to use before launching or controlling one.

| What exists for the requested target | Next action |
| --- | --- |
| A paused DAP session | Use its session ID immediately for stack, values or stepping. Preserve its current pause unless the user requested movement. |
| A running DAP session | Use its session ID. If the user asked to stop at a line, ensure that breakpoint exists and wait for it. For an immediate pause request use the connected control tool. |
| An attach already starting | Poll `debugger_setup` with `mode=status` and the configuration name, then refresh `debugger_status`. A bounded timeout calls for inspecting the launch and target output. |
| A saved configuration and a listening target | Use the saved configuration name to attach once. For a request to debug a named configuration, use its configured endpoint directly. |
| A known listening target without a saved configuration | Use its announced or user-supplied endpoint to configure and attach. |
| A local script to start, with no live session or waiting target | Inspect the project interpreter and start the target once. Use the saved local endpoint if one matches this invocation. |

For either live-session case, go straight to the requested debugging action. Skip Python preparation, listener startup and attach. A previous launch marked `started` can also belong to a finished process. Check the live session list. When the target process is already waiting for PyCharm, use its readiness output or the supplied endpoint. Opening a test TCP connection can consume the debugger connection. If a saved port is occupied by an unidentified process, resolve its identity before attaching.

Before starting a local process, check the matching configuration's `canDebug`. For a new configuration, or if its runner is unavailable, call `debugger_setup` with `mode=dap`, the intended configuration name and `start=false`, omitting the port. A `needs_input` response asking for a port confirms the DAP runner is available. For `runner_unavailable`, follow its install or enable call. Recheck the runner and sessions after any IDE restart, then continue.

## Start a local script only when needed

From the installed skill folder run `python3 scripts/dap_env.py inspect --project "$PROJECT"`. Pass `--python "$EXECUTABLE"` for a specified interpreter or known PyCharm SDK. For Poetry or another manager with an external environment, obtain its project interpreter and pass that executable. The helper checks project virtual environments, pyenv pins (including inherited pins), active environments and PATH. A single installed interpreter matching a version pin can also be resolved with uv.

If the result includes a debugpy version, use the returned Python directly. Only when debugpy is missing, run `prepare` with the same arguments and use the executable it returns. Preparation uses the environment's pip or uv. For a shared base interpreter it creates a project virtual environment with access to the base's installed packages. Report any environment created.

Launch from the intended working directory. Use the matching saved loopback port, or port 0 for a new configuration. Carry through the actual arguments:

```sh
"$TARGET_PYTHON" "$SKILL_DIR/scripts/dap_target.py" --port "$PORT" "$SCRIPT" "$@"
```

Keep the process handle and wait for its JSON line with `state=listening`. Use that host and port. A bind failure means this process did not acquire the endpoint. Recheck the session and listener before retrying. For a container, use the endpoint forwarded to the IDE and the target's source mapping.

## Attach and check the result

For a requested breakpoint, read the source and use the one-based line. Preserve an existing enabled breakpoint and respect conditions, disabled breakpoints and mute settings. If a breakpoint is needed, use `debugger_breakpoint` with `action=add` before attach or resume. When starting a new script for verification without a supplied line, choose a reachable executable statement.

Refresh status just before attaching. If the session has appeared, reuse it. With a matching saved configuration, call `debugger_setup` with `mode=dap` and its exact `configurationName`. For a new configuration also supply the actual host, port and any required `remoteRoot`. Use the returned session IDs for `already_active` and poll for `starting` or `started`. If the runner is missing, follow the returned installation call and recheck after any IDE prompt or restart. Resolve `settings_differ` against the requested endpoint before following any launch call.

For a requested stop, use `debugger_status` to verify the session ID, paused state, normalized file and line. Confirm the selected or top frame with `debugger_stack`. For a value request, inspect it in that frame. Leave the session at the verified pause unless the user requested resume or teardown. If execution never reaches the requested line, report the actual state. On failure clean up only the listener and temporary breakpoint created by this attempt.

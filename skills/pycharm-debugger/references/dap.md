# Set up and verify a Python DAP session

Both `:dap` and `:dab` run this workflow. Use it for live Python debugging with debugpy. For a saved execution, use the recording workflow. Keep the open project's absolute path, the intended target and the requested file and line together through verification.

1. **Check the IDE and target.** Discover the tools in the connected PyCharm MCP server. Use `debugger_status` to identify existing sessions and breakpoints. For a missing connection, follow the [MCP connection guide](pycharm.md). Read the target source. If no line was supplied, choose a reachable executable statement on the requested path. If the target itself is ambiguous, ask which script or listener to use. For a user-supplied listening endpoint, skip local Python preparation and startup.

2. **Prepare the local target.** From the skill folder run `python3 scripts/dap_env.py inspect --project "$PROJECT"`, then `prepare` with the same arguments. Pass `--python "$EXECUTABLE"` when the user specifies an interpreter or the project SDK is known. For Poetry or another manager with an external environment, obtain its project interpreter through that manager and pass the executable explicitly. The helper checks project virtual environments, pyenv pins (including inherited pins), active environments and PATH. A single installed interpreter matching a version pin can also be resolved with uv. Use the exact `python` returned by **prepare** for the target.

   Preparation imports debugpy to check availability. It installs a missing package with the selected environment’s pip, or with uv for pip-less environments. For a shared base interpreter it creates a project `.venv` with access to that base’s installed packages. Report the selected executable and any environment created. Preserve the user’s working directory, environment and script arguments. For a container, prepare Python inside the container when requested and use the forwarded endpoint reachable from PyCharm.

3. **Set the breakpoint and start one listener.** Keep a matching enabled breakpoint already in the IDE. Respect existing conditions or disabled breakpoints. Otherwise call `debugger_breakpoint` with `action=add`, the absolute file path and the one-based line. For a new local target, start the following as a long-running process from its intended working directory. Substitute the actual script, port and separate arguments:

   ```sh
   "$TARGET_PYTHON" "$SKILL_DIR/scripts/dap_target.py" --port 0 "$SCRIPT" "$@"
   ```

   Wait for its JSON line with `state=listening`. The listener binds to loopback. Port 0 asks the OS for a free port. Keep the process handle and use the returned host and port. A bind error means this process did not acquire the endpoint. A user-supplied listener needs no second launch.

4. **Attach.** Call `debugger_setup` with `mode=dap`, the actual `host`, `port`, a matching `configurationName`, and `start=false` to prepare the IDE configuration. For mapped source, include the absolute `remoteRoot` corresponding to the open project. Follow the returned launch call for a created or matching configuration. If settings differ, use a distinct configuration for the intended endpoint. If the official runner is missing, follow the returned `installRunner=true` call and recheck availability after any IDE prompt or restart. For an already active session, identify it before taking any action.

5. **Prove the pause.** Poll `debugger_status` for the intended configuration. Match its session ID, `paused=true`, and the expected normalized local file and line. Call `debugger_stack` with that session ID and confirm the selected or top frame maps to that position. For a user-requested value, read a simple in-scope binding at this pause. Report the interpreter and debugpy version when known, endpoint, file, line and session ID. Leave a successful session paused for the user unless they requested resume or teardown.

   Bound the verification wait. If the process exits, is still waiting, or pauses elsewhere, report that state. Check target output, session selection, muted or conditional breakpoints, and remote source mappings before considering another launch. On a failed setup clean up the listener and temporary breakpoint you created; preserve any pre-existing session or breakpoint. A successful launch response alone establishes only that PyCharm started the configuration.

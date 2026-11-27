# DAP setup ablation

Tested on macOS with a separate PyCharm 2026.3.0.1 instance, the 0.1.12 IDE plugin and a fresh project virtual environment using CPython 3.12.16. Both passes used this entry script, with a breakpoint requested at line 3:

```python
quantity = 3
price = 7
total = quantity * price
print(total)
```

| Stage | Observation |
| --- | --- |
| Baseline, before adding the DAP skill | The project interpreter reported “No module named debugpy”. Calling `debugger_setup` with `mode=dap` returned `needs_input` for a listener port. Status showed zero sessions and zero breakpoints. The existing IDE attach tool expects a separately prepared target. |
| Environment and listener preparation | The new helper detected the project’s `.venv`, installed debugpy 1.8.22 into it, and reported the selected executable. The target announced a bound loopback endpoint and waited for the IDE. |
| Attach and verification | MCP added the line breakpoint and started the matching attach configuration. Status showed a paused session at `orders.py:3`. A stack frame matched that file and line. Evaluating `quantity` returned the integer `3`. After resume, the target printed `21` and exited successfully. |

A separate check with real pyenv resolved an inherited `.python-version` to a pip-less virtual environment. Preparation installed debugpy there via uv and a second preparation reused it. An explicit interpreter path overrode the pin.

For a repeat on another machine, open a disposable project containing the script above, create a fresh project Python environment, and run the baseline checks before invoking `/pycharm-debugger:dap orders.py stop at orders.py:3`. Inspect status and stack at the pause before resuming. The endpoint and session ID are assigned per run. Remote/container and Windows attachment were outside this comparison.

## Repeating a live debug request

With IDE plugin 0.1.13, two successive target processes used the same saved attach configuration, loopback port and source mapping. For each process, a repeated attach while paused returned the existing session ID and preserved the breakpoint position. Repeating after resume returned that same ID with the session still running. The status list contained exactly one session for the configuration at each check. After the first process exited, the second target attached by configuration name and received a fresh session ID. Both printed `21`.

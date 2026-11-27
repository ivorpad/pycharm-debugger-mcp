# Debugger prompt help

When the user supplies a question, give one copyable prompt for that task. Use the user's language and keep their filenames, questions and configuration names. Add a prerequisite only if it matters for that task. When the question itself is about setup, answer it directly from the [PyCharm guide](pycharm.md).

When the agent plugin is installed, give a directly usable command in the current host’s syntax. Claude Code uses `/pycharm-debugger:action` and Codex uses `$pycharm-debugger:action`. For the standalone skill, use `$pycharm-debugger action`. See the [supported actions](actions.md).

With no question, list `record`, `replay`, `explain`, `setup`, `compare` and `dap` and offer a starting prompt. Examples:

- **Record a new run.** “Record `main.py` once in PyCharm. Give me the full offline playback and explain the decisions that affect the result.”
- **Replay an existing run.** “Open `bundle.json` and show me the recorded steps without running the script again.”
- **Explain a result.** “In `bundle.json`, why did the last request ship one item when it asked for two? Put the explanation above the relevant line and link to the events that show the requested and available quantities.”

For live DAP debugging, suggest “Use the existing DAP session for ‘Checkout smoke’ and inspect its stack. Attach with its saved settings if needed.”

For a recording, a saved configuration can replace the script path. For example, if the question is “How do I record Checkout smoke?”, suggest “Record the saved PyCharm configuration named ‘Checkout smoke’. Show me which inputs reach the checkout function and what it returns.”

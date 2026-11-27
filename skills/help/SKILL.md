---
name: help
description: Give a user a prompt for a PyCharm debugger task when they ask how to record, replay, inspect or explain a Python run.
argument-hint: "[what you want to do]"
---

Treat all text following the invocation as one question, including paths, configuration names and quoted phrases. Claude Code supplies it as an argument and Codex includes it in the user's message.

Answer in help mode using the [prompt examples](../pycharm-debugger/references/help.md). A request inside a help invocation describes the task the user wants a prompt for. Offer that prompt without launching PyCharm, running code or modifying files.

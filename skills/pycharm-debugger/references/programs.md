# Run a debugger program

From the extracted skill directory, install its declared MCPorter dependency with Node 24+ and npm. Use a writable copy of the skill if its installation directory is read-only.

```text
npm install --no-package-lock
```

Save your program as an ES module (`.mjs`) on the execution host. Its default export receives `call(tool, args)` followed by your command-line arguments as strings. Supply the MCPorter config file and server alias for the already selected IDE/project. Paths may be absolute or relative to the launching directory. Quote each path or argument containing spaces. No global npm package is required.

```text
node scripts/run-debugger.mjs "my config.json" "my-ide" "inspect session.mjs" "XDebugSessionId(uid=8)"
```

For example, the following `inspect session.mjs` reads status and fetches the stack only if the selected session is still paused. Substitute the current session ID from your debugger status call. For a server exposing debugger tools directly, use its advertised name and argument schema, for example `await call('debugger_stack', {sessionId: id})`. For an `execute_tool` server, use its command syntax, as below.

```js
export default async function (call, id) {
  const execute = command => call('execute_tool', { command });
  const status = (await execute('debugger_status')).json();
  const session = status.sessions.find(s => s.sessionId === id);
  if (!session?.paused || session.stopped !== false) return 'session unavailable or running';
  if (!/^[\w().=:-]+$/.test(id)) throw Error('Unexpected session ID syntax');
  const stack = (await execute(`debugger_stack --sessionId ${id}`)).json();
  if (stack?.sessionId !== id || !Array.isArray(stack.frames)) throw Error('Unconfirmed stack');
  return `paused with ${stack.frames.length} frames`;
}
```

Each awaited call returns MCPorter’s result object, including `result.raw` and `result.json()`, after flushing the original envelope to disk. A successful transport response confirms receipt. Check the tool’s own outcome before issuing a dependent command. Keep commands sequential and set bounds appropriate to the task. After an ambiguous mutation, end the program and re-observe status and the relevant debugger state before deciding on another action. A timeout does not cancel a step. The runner ends a sequence on an MCP/tool error, reported timeout, or transport failure. A thrown call error carries `error.result` when a response was received.

### Example with an explicit step limit

Save this program as `steps.mjs` to reproduce a request for a specific number of step-overs. Its guards use PyCharm's observed `execute_tool` envelope, a single text block containing the debugger JSON. Another program can use different tools, limits and result checks.

```js
export default async function (call, id, limitText) {
  const limit = Number(limitText);
  if (!Number.isSafeInteger(limit) || limit < 1) throw Error('Supply a positive step limit');
  if (!id || !/^[\w().=:-]+$/.test(id)) throw Error('Supply the selected session ID');
  for (let step = 0; step < limit; step++) {
    const command = `debugger_control --action step_over --timeoutMs 10000 --sessionId ${id}`;
    const result = await call('execute_tool', { command });
    const value = result.json();
    if (result.raw.content?.length !== 1 || result.raw.content[0].type !== 'text' ||
        result.raw.structuredContent !== undefined || value?.sessionId !== id ||
        value.action !== 'step_over') throw Error('Uncertain step; re-observe session');
    if (value.stopped === true || value.outcome === 'stopped') return 'session stopped';
    if (value.outcome !== 'paused' || value.requested !== true || value.paused !== true ||
        value.stopped !== false || value.frameReady !== true) throw Error('Unconfirmed pause; re-observe session');
  }
  return `completed ${limit} step-overs`;
}
```

```text
node scripts/run-debugger.mjs "my config.json" "my-ide" steps.mjs "XDebugSessionId(uid=8)" 5
```

### Read selected evidence

The launcher prints the absolute results and diagnostics paths before the program runs. It prints one final JSON summary with the call count and a reason limited to 160 characters. Return a short status string or throw an error with a short reason. Program and runtime stdout/stderr go to the private diagnostics file. The result file contains one JSONL record per returned or thrown call, in order. A process killed during a call can leave its result unknown. Re-observe the session before continuing.

For a portable reader, save the following as `inspect.mjs`. Run it with the printed results path for the last completed call, or add a call number to select that row. It prints only the selected fields. An incomplete trailing record can occur while the writer is appending.

```js
import { createReadStream } from 'node:fs';
import { createInterface } from 'node:readline';
const [file, number] = process.argv.slice(2);
let selected;
for await (const line of createInterface({ input: createReadStream(file), crlfDelay: Infinity })) {
  let row;
  try { row = JSON.parse(line); } catch { break; }
  if (number && row.call !== Number(number)) continue;
  selected = { call: row.call, tool: row.tool, status: row.status };
  if (number) break;
}
console.log(selected);
```

```text
node inspect.mjs "path to results.jsonl" 2
```

The host’s temporary directory holds the run files. On POSIX the run directory is mode 0700 and both files are mode 0600. On Windows the launcher grants the current user access on the empty run directory and disables inherited permissions before writing evidence. After inspection, delete the printed run directory with the host file manager.

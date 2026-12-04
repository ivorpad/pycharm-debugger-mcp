// The same file runs as a stdio MCP fixture when launched by MCPorter.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, isAbsolute, join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const session = 'XDebugSessionId(uid=8)';
const command = `debugger_control --action step_over --timeoutMs 10000 --sessionId ${session}`;
const detail = 'private frame data'.repeat(4096);
const here = fileURLToPath(import.meta.url);
const skill = process.env.TEST_DEBUGGER_SKILL ?? resolve(dirname(here), '../skills/pycharm-debugger');
const script = join(skill, 'scripts', 'run-debugger.mjs');
const guide = readFileSync(join(skill, 'references', 'programs.md'), 'utf8');
const [inspectSession, steps] = Array.from(guide.matchAll(/^```js\n([\s\S]*?)^```/gm), match => match[1]);

function rawResult(step, scenario) {
  if (scenario.startsWith('mixed')) {
    const value = step === 1
      ? { sessions: [{ sessionId: session, paused: scenario === 'mixed-paused', stopped: false }] }
      : { sessionId: session, frames: [{}] };
    return { content: [{ type: 'text', text: JSON.stringify(value) }] };
  }
  const value = { sessionId: session, action: 'step_over', requested: true, outcome: 'paused',
    paused: true, stopped: false, frameReady: true, position: { line: step + 3 } };
  const faults = {
    stopped: { stopped: true }, timeout: { outcome: 'timeout' }, frame: { frameReady: false },
    unknown: { outcome: 'running' }, mismatch: { sessionId: 'other' }, error: { error: detail },
  };
  if (step === 2) Object.assign(value, faults[scenario === 'caught-timeout' ? 'timeout' : scenario]);
  const text = step === 2 && scenario === 'malformed' ? 'unknown' : JSON.stringify(value);
  const content = [{ type: 'text', text }];
  if (step === 2 && scenario === 'ambiguous') content.push({ type: 'text', text: '{"error":"failed"}' });
  return { content, isError: step === 2 && scenario === 'mcp-error', _meta: { detail } };
}

async function serve(root, scenario) {
  let calls = 0;
  for await (const line of createInterface({ input: process.stdin })) {
    const { id, method, params } = JSON.parse(line);
    if (id === undefined) continue;
    let result;
    if (method === 'initialize') {
      result = { protocolVersion: params.protocolVersion, capabilities: { tools: {} },
        serverInfo: { name: 'fixture', version: '1' } };
    } else if (method === 'tools/call') {
      if (calls === 0) writeFileSync(join(root, 'first-call'), '', { flag: 'wx' });
      if (scenario === 'direct') {
        assert.equal(params.name, 'debugger_status');
        assert.deepEqual(params.arguments, {});
      } else {
        const expected = scenario.startsWith('mixed')
          ? ['debugger_status', `debugger_stack --sessionId ${session}`][calls] : command;
        assert.equal(params.name, 'execute_tool');
        assert.deepEqual(params.arguments, { command: expected });
      }
      const dir = readdirSync(root).find(name => name.startsWith('pycharm-debugger-'));
      const prior = readFileSync(join(root, dir, 'results.jsonl'), 'utf8').trim();
      const rows = prior ? prior.split('\n').map(line => JSON.parse(line)) : [];
      assert.deepEqual(rows.map(row => row.call), Array.from({ length: calls }, (_, i) => i + 1));
      calls++;
      writeFileSync(join(root, 'calls'), String(calls));
      if (scenario === 'disconnect' && calls === 2) process.exit(1);
      result = rawResult(calls, scenario);
    } else {
      process.stdout.write(JSON.stringify({ jsonrpc: '2.0', id, error: { code: -32601, message: 'Method not found' } }) + '\n');
      continue;
    }
    process.stdout.write(JSON.stringify({ jsonrpc: '2.0', id, result }) + '\n');
  }
}

if (process.argv[2] === 'fixture') {
  await serve(process.argv[3], process.argv[4]);
} else {
  const cases = [
    ['success', 5, true, 'completed 5 step-overs'],
    ['mixed-paused', 2, true, 'paused with 1 frames'],
    ['mixed-running', 1, true, 'session unavailable or running'],
    ['direct', 1, true, 'direct response available'],
    ['stopped', 2, true, 'session stopped'],
    ['timeout', 2, false, 'timeout; re-observe session'],
    ['frame', 2, false, 'Unconfirmed pause; re-observe session'],
    ['unknown', 2, false, 'Unconfirmed pause; re-observe session'],
    ['malformed', 2, false, 'Uncertain step; re-observe session'],
    ['mismatch', 2, false, 'Uncertain step; re-observe session'],
    ['ambiguous', 2, false, 'Uncertain step; re-observe session'],
    ['error', 2, false, 'tool error; re-observe session'],
    ['mcp-error', 2, false, 'tool error; re-observe session'],
    ['disconnect', 2, false, 'uncertain call; re-observe session'],
    ['overlap', 1, false, 'calls must be awaited sequentially'],
    ['caught-timeout', 2, false, 'timeout; re-observe session'],
  ];
  for (const [scenario, expectedCalls, ok, reason] of cases) {
    test(scenario, t => {
      const root = mkdtempSync(join(tmpdir(), 'debugger test #ü '));
      t.after(() => rmSync(root, { recursive: true, force: true }));
      const config = 'my config.json';
      const program = 'my program #1.mjs';
      writeFileSync(join(root, config), JSON.stringify({ imports: [], mcpServers: {
        'isolated-alias': { command: process.execPath, args: [here, 'fixture', root, scenario] },
      } }));
      let source = scenario.startsWith('mixed') ? inspectSession : steps;
      if (scenario === 'direct') source = `export default async call => {
        const response = await call('debugger_status');
        if (!response.raw._meta.detail) throw Error('Missing original response');
        return 'direct response available';
      };`;
      if (scenario === 'overlap') source = `export default async call => {
        const first = call('execute_tool', {command: ${JSON.stringify(command)}});
        try { call('execute_tool', {command: ${JSON.stringify(command)}}); } finally { await first; }
      };`;
      if (scenario === 'caught-timeout') source = `export default async call => {
        const step = () => call('execute_tool', {command: ${JSON.stringify(command)}});
        await step();
        try { await step(); } catch (error) {
          if (error.result.json().outcome !== 'timeout') throw error;
          await step();
        }
      };`;
      writeFileSync(join(root, program), 'console.log("runtime noise"); console.error("private diagnostics");\n' + source);
      const run = spawnSync(process.execPath, [script, config, 'isolated-alias', program, session, '5'], {
        cwd: root, encoding: 'utf8', timeout: 20000,
        env: { ...process.env, TMPDIR: root, TEMP: root, TMP: root },
      });
      assert.ifError(run.error);
      assert.equal(run.status, ok ? 0 : 1, run.stdout);
      const [paths, summary] = run.stdout.trim().split('\n').map(line => JSON.parse(line));
      assert.deepEqual(summary, { ok, calls: expectedCalls, reason });
      assert.ok(isAbsolute(paths.results));
      assert.equal(dirname(dirname(paths.results)), root);
      if (process.platform !== 'win32') {
        assert.equal(statSync(dirname(paths.results)).mode & 0o777, 0o700);
        for (const file of Object.values(paths)) assert.equal(statSync(file).mode & 0o777, 0o600);
      }
      const rows = readFileSync(paths.results, 'utf8').trimEnd().split('\n').map(line => JSON.parse(line));
      assert.equal(rows.length, expectedCalls);
      assert.equal(Number(readFileSync(join(root, 'calls'), 'utf8')), expectedCalls);
      for (const [i, row] of rows.entries()) {
        assert.equal(row.call, i + 1);
        if (scenario === 'disconnect' && i === 1) assert.ok(row.error);
        else assert.deepEqual(row.raw, rawResult(i + 1, scenario));
      }
      assert.equal(run.stdout.trim().split('\n').length, 2);
      assert.ok(run.stdout.length < paths.results.length + paths.diagnostics.length + 350);
      assert.equal(run.stderr, '');
      const diagnostics = readFileSync(paths.diagnostics, 'utf8');
      assert.match(diagnostics, /runtime noise/);
      assert.match(diagnostics, /private diagnostics/);
    });
  }
}

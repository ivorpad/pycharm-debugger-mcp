import { appendFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const [results, configPath, server, program, ...args] = process.argv.slice(2);
let calls = 0;
let failure;
const parentExited = () => process.exit(1);
process.once('disconnect', parentExited);

async function run() {
  const { createRuntime, createServerProxy } = await import('mcporter');
  const { default: orchestrate } = await import(pathToFileURL(program).href);
  const runtime = await createRuntime({ configPath });
  let pending;
  let finished = false;
  try {
    const proxy = createServerProxy(runtime, server);
    async function record(tool, args) {
      const row = { call: ++calls, tool, args };
      let result;
      try {
        result = await proxy.call(tool, { args });
        row.raw = result.raw;
        const value = result.json();
        if (row.raw?.isError || value?.error != null) failure = 'tool error; re-observe session';
        if (value?.outcome === 'timeout') failure = 'timeout; re-observe session';
      } catch (error) {
        row.error = String(error);
        failure = 'uncertain call; re-observe session';
      }
      row.status = failure ?? 'returned';
      try {
        appendFileSync(results, JSON.stringify(row) + '\n', { flush: true });
      } catch (error) {
        failure = 'evidence write failed; re-observe session';
        throw error;
      }
      if (failure) throw Object.assign(Error(failure), { result });
      return result;
    }

    function call(tool, args = {}) {
      if (pending || finished || failure) {
        failure ??= 'calls must be awaited sequentially';
        throw Error(failure);
      }
      pending = record(tool, args).finally(() => { pending = undefined; });
      return pending;
    }

    const reason = await orchestrate(call, ...args);
    if (pending) throw Error('Program returned before awaiting its call');
    if (failure) throw Error(failure);
    return typeof reason === 'string' ? reason.slice(0, 160) : 'complete';
  } finally {
    finished = true;
    try {
      await pending;
    } finally {
      await runtime.close();
    }
  }
}

try {
  const reason = await run();
  process.send({ ok: true, calls, reason });
} catch (error) {
  console.error(error);
  process.send({ ok: false, calls, reason: failure ?? String(error.message ?? error).slice(0, 160) });
  process.exitCode = 1;
} finally {
  process.off('disconnect', parentExited);
  process.disconnect();
}

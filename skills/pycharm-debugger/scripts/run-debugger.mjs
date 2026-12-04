// Only this launcher writes to the caller's terminal.
import { execFileSync, fork } from 'node:child_process';
import { once } from 'node:events';
import { closeSync, mkdtempSync, openSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

async function main() {
  const [config, server, program, ...args] = process.argv.slice(2);
  if (!config || !server || !program) throw Error('Usage: node run-debugger.mjs CONFIG SERVER PROGRAM [ARG ...]');
  const dir = mkdtempSync(join(resolve(tmpdir()), 'pycharm-debugger-'));
  if (process.platform === 'win32') {
    // Node's POSIX mode bits do not restrict access on Windows. Set the ACL
    // on the empty directory before creating files, even for a shared TEMP.
    const system = join(process.env.SystemRoot, 'System32');
    const user = execFileSync(join(system, 'whoami.exe'), ['/user', '/fo', 'csv', '/nh'], { encoding: 'utf8' });
    const sid = user.match(/"(S-1-[\d-]+)"\s*$/i)?.[1];
    if (!sid) throw Error('Could not identify the Windows user for private evidence');
    execFileSync(join(system, 'icacls.exe'), [dir, '/inheritance:r', '/grant:r', `*${sid}:(OI)(CI)F`], { stdio: 'ignore' });
  }
  const results = join(dir, 'results.jsonl');
  const diagnostics = join(dir, 'runtime.log');
  closeSync(openSync(results, 'ax', 0o600));
  const log = openSync(diagnostics, 'wx', 0o600);
  console.log(JSON.stringify({ results, diagnostics }));
  let child;
  try {
    child = fork(new URL('./debugger-program.mjs', import.meta.url),
      [results, resolve(config), server, resolve(program), ...args],
      { execArgv: [], stdio: ['ignore', log, log, 'ipc'] });
  } finally {
    closeSync(log);
  }
  let summary;
  child.on('message', message => { summary = message; });
  const [code] = await once(child, 'close');
  const ok = code === 0 && summary?.ok === true;
  const reason = typeof summary?.reason === 'string' ? summary.reason.slice(0, 160) : 'worker exited; re-observe session';
  console.log(JSON.stringify({ ok, calls: summary?.calls ?? null, reason }));
  if (!ok) process.exitCode = 1;
}

main().catch(error => {
  console.error(JSON.stringify({ error: String(error.message).slice(0, 160) }));
  process.exitCode = 1;
});

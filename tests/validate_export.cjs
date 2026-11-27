// node tests/validate_export.cjs EXECUTION_LAB_DIRECTORY EXPORTED_BUNDLE_DIRECTORY
// Compare both bundles with the original run and the consumer's protocol implementation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const [lab, output] = process.argv.slice(2).map(p => path.resolve(p));
const core = require(path.join(lab, 'core.js'));
const run = path.dirname(output);
const read = p => fs.readFileSync(p, 'utf8');
const bundle = JSON.parse(read(path.join(output, 'bundle.json')));
const ablated = JSON.parse(read(path.join(output, 'evidence-only.json')));
const raw = read(path.join(run, 'steps.jsonl')).trimEnd();
const steps = raw ? raw.split('\n').map(line => JSON.parse(line)) : [];
const meta = JSON.parse(read(path.join(run, 'recording.json')));
const noted = path.join(run, 'explained.html');
const notes = fs.existsSync(noted) ? JSON.parse(read(noted).match(/id="notes">(.*?)<\/script>/s)[1]) : {};
const preview = value => value.kind === 'unavailable' ? value.message : value.text;

async function verify() {
  for (const recording of [bundle, ablated]) {
    const validation = core.validateBundle(recording);
    assert.ok(validation.ok, validation.errors.join('\n'));
    const hashes = await core.verifySourceHashes(recording);
    assert.ok(hashes.ok, hashes.errors.join('\n'));
  }
  assert.deepEqual(ablated, {...bundle, presentation: {...bundle.presentation, annotations: []}});
  assert.equal(bundle.events.length, steps.length);
  assert.equal(bundle.events.length, meta.count);
  assert.equal(bundle.run.id, path.basename(run));
  assert.deepEqual(Object.fromEntries(bundle.presentation.annotations.map(a => {
    assert.deepEqual(a.evidenceIds, [a.eventId]);
    return [a.eventId, a.text];
  })), notes);

  const sources = new Map(bundle.sources.map(s => [s.id, s]));
  for (const s of bundle.sources)
    assert.equal(s.code, meta.sourceText?.[s.path] ?? meta.sources[s.path].join('\n'));
  for (const [i, e] of bundle.events.entries()) {
    const row = steps[i], snap = e.snapshot;
    assert.equal(e.id, String(row.id));
    assert.equal(e.seq, row.id);
    assert.equal(snap.reason, row.kind);
    assert.equal(snap.context.threadId, String(row.thread));
    assert.deepEqual(snap.frames.map(f => f.invocationId), [row.call, ...row.stack].map(String));
    if (snap.position) {
      assert.equal(snap.position.line, row.line);
      assert.equal(sources.get(snap.position.sourceId).path, row.file);
    } else assert.ok(row.line < 1 || !meta.sources[row.file]?.[row.line - 1]);
    assert.deepEqual(Object.fromEntries(snap.values.map(v => [v.name, preview(v.value)])), row.locals);
    if (Object.hasOwn(row, 'value')) assert.equal(preview(snap.result), row.value);
    if (row.exception) assert.equal(snap.exception.type, row.exception);
    assert.equal(core.renderFingerprint(ablated, e.id), core.renderFingerprint(bundle, e.id));
  }
  const viewer = read(path.join(output, 'execution_lab.html'));
  const catalog = JSON.parse(viewer.match(/<script id="catalog-data" type="application\/json">(.*?)<\/script>/s)[1]);
  assert.deepEqual(catalog[0].bundle, bundle);
  console.log('Verified ' + steps.length + ' event fingerprints, ' + sources.size + ' source hashes and ' +
    Object.keys(notes).length + ' attached notes against the saved run.');
}
verify().catch(error => { console.error(error); process.exitCode = 1; });

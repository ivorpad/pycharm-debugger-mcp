#!/usr/bin/env node
// Run the actual embedded viewer against a recorded script, using a small DOM double.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[2], 'utf8');

class Element {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.checked = true;
    this.textContent = '';
    this.classList = {
      add: name => { this.className = name; },
      remove: () => { this.className = ''; }
    };
  }
  setAttribute(key, value) { this[key] = value; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  click() { if (!this.disabled) this.onclick(); }
}
const nodes = new Map();
for (const [, tag, id] of html.matchAll(/<(\w+)\b[^<>]*?\bid="([^"]+)"/g))
  nodes.set(id, new Element(tag));
const $ = id => nodes.get(id);
for (const key of ['notes', 'execution-data']) {
  $(key).textContent = html.match(new RegExp('id="' + key + '">([\\s\\S]*?)</script>'))[1];
}
const {events, recording} = JSON.parse($('execution-data').textContent);
const document = {getElementById: $, createElement: tag => new Element(tag), addEventListener() {}};
vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {document});
assert.equal(events.length, recording.count);
assert.equal($('prev').disabled, true);
for (const e of events) {
  assert.equal($('slider').value, e.id);
  assert.equal($('file').textContent, e.file);
  const line = $('source').children[e.line - 1];
  if (recording.sources[e.file].length && e.line > 0) {
    assert.equal(line.className, 'current');
    assert.equal(line.children[1].textContent, recording.sources[e.file][e.line - 1] || ' ');
  }
  const observed = $('values').children.map(r => r.children.map(c => c.children[0]?.textContent ?? c.textContent));
  for (const [name, value] of Object.entries(e.locals))
    assert.equal(observed.find(r => r[0] === name)[1], value);
  const position = $('position').textContent;
  $('explain').checked = false;
  $('explain').onchange();
  assert.equal($('explanation').hidden, true);
  assert.equal($('guides').hidden, true);
  assert.equal($('position').textContent, position);
  $('explain').checked = true;
  $('explain').onchange();
  assert.ok($('prose').textContent);
  if (e.id < events.length) $('next').click();
}
assert.equal($('next').disabled, true);
const guides = $('guideLinks').children;
for (const guide of guides) {
  guide.click();
  assert.ok($('note').textContent);
  assert.equal($('annotation').hidden, false);
}
$('slider').value = events.length;
$('slider').oninput();
if (events.length > 1) {
  $('prev').click();
  assert.equal($('slider').value, events.length - 1);
}
const nested = events.find(event => event.parent && Object.keys(event.locals).length);
if (nested) {
  $('slider').value = nested.id;
  $('slider').oninput();
  assert.equal($('stack').children.length, nested.stack.length + 1);
  $('values').children[0].children[0].children[0].click();
  assert.equal($('historyPanel').hidden, false);
  assert.ok($('history').children.length);
  $('caller').click();
  assert.equal(events[$('slider').value - 1].call, nested.parent);
}
console.log('Checked source, values, navigation and explanation toggle for ' + events.length + ' events');

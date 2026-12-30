// Node tests: pure helpers + simulated page edits (DOM stub).
// Run: node tests/conflict.test.mjs
import fs from 'node:fs';
import assert from 'node:assert';

const root = new URL('..', import.meta.url).pathname;
const html = fs.readFileSync(root + 'examples/japan-7days/index.html', 'utf8');
const js = html.match(/<script>([\s\S]*?)<\/script>\s*<\/body>/)[1];
const japan = JSON.parse(fs.readFileSync(root + 'examples/japan-7days/plan.json', 'utf8'));
const kyoto = JSON.parse(fs.readFileSync(root + 'examples/kyoto-3days/plan.json', 'utf8'));

// --- pure helpers ---
const mod = {exports: {}};
new Function('module', 'exports', js)(mod, mod.exports);
const T = mod.exports;
const clone = x => JSON.parse(JSON.stringify(x));

assert.equal(T.computeCosts(japan).total, 464000, 'japan total');
assert.equal(T.computeCosts(kyoto).total, 89760, 'kyoto total');
assert.deepEqual(T.computeConflicts(japan).map(w => w.length), [0,0,0,0,0,0,0,0], 'japan starts conflict-free');
assert.deepEqual(T.computeConflicts(kyoto).map(w => w.length), [0,0,0], 'kyoto starts conflict-free');

// change shinkansen departure earlier -> conflict in day 3 (index 2)
let p = clone(japan);
p.transport_legs[1].depart_time = '09:45';
let c = T.computeConflicts(p);
assert.ok(c[2].some(w => w.level === 'error' && w.message.includes('太近了') && w.message.includes('新干线')), 'too-close warning: ' + JSON.stringify(c[2]));
p.transport_legs[1].depart_time = '09:20';
c = T.computeConflicts(p);
assert.ok(c[2].some(w => w.message.includes('撞上了')), 'in-transit warning');
p.transport_legs[1].depart_time = '10:00';
assert.deepEqual(T.computeConflicts(p).map(w => w.length), [0,0,0,0,0,0,0,0], 'resolved -> warnings gone');

// arrival too close
p = clone(japan); p.transport_legs[0].arrive_time = '14:30';
c = T.computeConflicts(p);
assert.ok(c[0].some(w => w.message.includes('到达东京太近')), 'arrival buffer warning');

// item overlap
p = clone(japan); p.days[1].items[1].time = '09:30';
c = T.computeConflicts(p);
assert.ok(c[1].some(w => w.level === 'error' && w.message.includes('时间重叠')), 'overlap warning');

// move item across days
p = clone(japan);
const before = p.days[1].items.length;
T.moveItem(p, 1, 0, 3);
assert.equal(p.days[1].items.length, before - 1);
assert.equal(p.days[3].items.at(-1).name, '明治神宫');

// add / delete day shifts leg day_index
p = clone(japan);
T.insertDay(p, 2);
assert.equal(p.days.length, 9);
assert.equal(p.transport_legs[1].day_index, 3, 'leg shifted after insert');
T.deleteDay(p, 2);
assert.equal(p.days.length, 8);
assert.equal(p.transport_legs[1].day_index, 2, 'leg shifted back after delete');

// --- simulated page: edit transport time, move item, save, reload ---
function makePage(storage) {
  const els = {};
  const mk = id => els[id] ??= {
    id, innerHTML: '', textContent: id === 'plan-data' ? JSON.stringify(japan) : '',
    style: {}, dataset: {}, classList: {toggle() {}, add() {}, remove() {}},
    listeners: {}, addEventListener(ev, fn) { this.listeners[ev] = fn; },
    querySelector() { return mk(id + ':q'); }, closest() { return null; },
  };
  const docHandlers = {};
  const document = {
    title: japan.title, body: mk('body'),
    getElementById: mk,
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener(ev, fn) { docHandlers[ev] = fn; },
  };
  const localStorage = {
    getItem: k => storage[k] ?? null,
    setItem: (k, v) => { storage[k] = v; },
    removeItem: k => { delete storage[k]; },
  };
  new Function('document', 'localStorage', 'window', 'confirm', js)(
    document, localStorage, {}, () => true);
  return {els, docHandlers};
}
const storage = {};
let page = makePage(storage);
page.els['edit-toggle'].listeners.click();              // 调整行程
page.docHandlers.input({target: {dataset: {scope: 'leg', idx: '1', field: 'depart_time'}, value: '09:45'}});
assert.ok(!Object.values(storage).some(v => v.includes('09:45')), 'not saved before 保存行程');
page.docHandlers.change({target: {dataset: {moveTo: '', day: '1', idx: '0'}, value: '3'}});
page.els['save-plan'].listeners.click();                 // 保存行程
const saved = JSON.parse(Object.values(storage).find(v => v.includes('transport_legs')));
assert.equal(saved.plan.transport_legs[1].depart_time, '09:45', 'transport edit persisted');
assert.equal(saved.plan.days[3].items.at(-1).name, '明治神宫', 'cross-day move persisted');
page = makePage(storage);                                 // reload restores edits
page.els['edit-toggle'].listeners.click();
page.els['save-plan'].listeners.click();
const saved2 = JSON.parse(Object.values(storage).find(v => v.includes('transport_legs')));
assert.equal(saved2.plan.transport_legs[1].depart_time, '09:45', 'edits survive reload');

// --- UI wording ---
for (const word of ['调整行程', '保存行程', '移到', '停留多久', '撤销']) assert.ok(html.includes(word), word);
for (const banned of ['编辑行程', '恢复原始计划', '导出 plan', '导入 plan']) assert.ok(!html.includes(banned), banned);

console.log('all tests passed');

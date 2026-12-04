/* Engine regression for the 2026-12 editorial audit. Run: node scripts/verify-engine.cjs */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const sandbox = { module: { exports: {} } };
vm.runInNewContext(fs.readFileSync(path.join(root, 'js/insure.js'), 'utf8'), sandbox);
const INS = sandbox.module.exports;
let checks = 0;
function near(actual, expected, label, tol = 1e-12) { checks++; assert.ok(Math.abs(actual - expected) < tol, `${label}: ${actual} != ${expected}`); }

// INS.prob("death", …, table) must use the requested life table (the index hero asks for "pop").
function deathBy(age, years, sex, table) {
  let alive = 1, cum = 0;
  for (let k = 0; k < years; k++) { const q = INS.qx(age + k, sex, table); cum += alive * q; alive *= 1 - q; }
  return cum;
}
for (const sex of ['m', 'f']) for (const table of ['pop', 'insured']) for (const [age, years] of [[32, 33], [20, 80], [70, 30]]) {
  near(INS.prob('death', age, years, sex, table), deathBy(age, years, sex, table), `death ${sex} ${table} ${age}+${years}`);
}
checks++; assert.ok(INS.prob('death', 32, 33, 'm', 'pop') > INS.prob('death', 32, 33, 'm', 'insured'), 'population mortality exceeds insured mortality');
near(INS.prob('death', 32, 33, 'm'), deathBy(32, 33, 'm', 'pop'), 'default table is pop');

// INS.insAge: half-birthday steps, month-end and leap-day birthdays, string dates read as local days.
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
for (const [birth, ref, full, ins, next] of [
  ['1994-05-20', '2026-11-19', 32, 32, '2026-11-20'],
  ['1994-05-20', '2026-11-20', 32, 33, '2027-11-20'],
  ['1994-05-20', '2026-05-19', 31, 32, '2026-11-20'],
  ['1994-08-31', '2027-02-27', 32, 32, '2027-02-28'],
  ['1994-08-31', '2027-02-28', 32, 33, '2028-02-29'],
  ['1996-02-29', '2026-02-27', 29, 30, '2026-08-29'],
  ['1996-02-29', '2026-02-28', 30, 30, '2026-08-29'], // 민법: 2월 29일생은 평년에 2월 28일로 나이가 찬다
  ['1996-02-29', '2026-08-29', 30, 31, '2027-08-29'],
]) {
  const r = INS.insAge(birth, ref);
  checks++; assert.deepEqual([r.full, r.insurance, ymd(r.nextChange)], [full, ins, next], `insAge ${birth} @ ${ref}`);
}

console.log(`engine: ${checks} checks passed.`);

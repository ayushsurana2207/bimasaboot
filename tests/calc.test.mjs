import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { estimate, inr } from '../app/static/calc.js';
const { abhi, star_fho: star, sbi } = JSON.parse(readFileSync(new URL('../app/samples/compare.json', import.meta.url)));
const eye = { treatment: 'cataract', quote: 60000, sum: 500000, waited: true, copayApplies: false, rent: 5000, nights: 2 };
const knee = { ...eye, treatment: 'knee', quote: 250000 };

test('facts read from the real policies', () => {
  const months = (p) => ['cataract', 'knee', 'hernia', 'gallbladder'].map((t) => p.waits[t].months);
  assert.deepEqual([months(abhi), months(star), months(sbi)], [[24, 36, 24, 24], [24, 24, 24, 24], [24, 48, 24, 24]]);
  for (const p of [abhi, star, sbi]) { assert.equal(p.maternity.status, 'excluded'); assert.equal(p.room.proportionate, true); }
});
test('cataract: 40,000 cap then 5% co-pay', () => { const e = estimate(abhi, eye); assert.deepEqual([e.state, e.pays, e.you], ['limited', 38000, 22000]); });
test('cataract: 25% rule wins on a small sum insured', () => assert.equal(estimate(abhi, { ...eye, sum: 100000 }).pays, 23750));
test('cataract ignores room rent', () => assert.equal(estimate(abhi, { ...eye, rent: 20000 }).pays, 38000));
test('knee: a room within the limit leaves only the co-pay', () => { const e = estimate(abhi, knee); assert.deepEqual([e.state, e.pays, e.you], ['covered', 237500, 12500]); });
test('knee: a room at twice the limit halves the whole bill', () => {
  const e = estimate(abhi, { ...knee, rent: 10000 });
  assert.deepEqual([e.state, e.room.cut, e.pays, e.you], ['limited', 125000, 118750, 131250]);
});
test('never pays more than the sum insured', () => assert.equal(estimate(star, { ...knee, quote: 400000, sum: 300000 }).pays, 300000));
test('Star: rupee room limit stops at 4 lakh; above that it is a room type, so no cut is invented', () => {
  assert.deepEqual(star.room.bands.map((b) => [b.sum, b.amount]), [[100000, 2000], [200000, 2000], [300000, 5000], [400000, 5000]]);
  assert.equal(star.limits.cataract.bands.length, 9);
  assert.equal(estimate(star, { ...knee, rent: 10000 }).room.cap, null);
  assert.equal(estimate(star, { ...knee, sum: 400000, rent: 10000 }).pays, 125000);
});
test('waiting and maternity pay nothing', () => {
  assert.equal(estimate(sbi, { ...knee, waited: false }).state, 'waiting');
  assert.deepEqual(estimate(sbi, { ...eye, treatment: 'maternity' }), { state: 'excluded', pays: 0, you: 60000 });
});
test('Star: co-pay only when it applies', () => {
  assert.equal(estimate(star, eye).pays, 40000);
  assert.equal(estimate(star, { ...eye, copayApplies: true }).pays, 32000);
});
test('unknown stays unknown', () => {
  assert.equal(estimate(star, { ...eye, sum: 700000 }).state, 'unknown');
  assert.equal(estimate({ ...star, maternity: null }, { ...eye, treatment: 'maternity' }).state, 'unknown');
});
test('Indian digit grouping', () => assert.equal(inr(1234567), '₹12,34,567'));

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { estimate, inr } from '../app/static/calc.js';
const load = (k) => JSON.parse(readFileSync(new URL(`../app/samples/${k}.json`, import.meta.url)));
const abhi = load('abhi'), star = load('star_fho');
const base = { quote: 60000, sum: 500000, waited: true, copayApplies: false };

test('Aditya Birla: 40,000 cap then 5% co-pay', () => {
  const e = estimate(abhi, base);
  assert.deepEqual([e.state, e.pays, e.you], ['limited', 38000, 22000]);
});
test('Aditya Birla: 25% rule wins on a small sum insured', () => assert.equal(estimate(abhi, { ...base, sum: 100000 }).pays, 23750));
test('Aditya Birla: quote under the cap still has co-pay', () => {
  const e = estimate(abhi, { ...base, quote: 30000 });
  assert.deepEqual([e.state, e.you], ['covered', 1500]);
});
test('waiting period means nothing is paid', () => assert.deepEqual(estimate(abhi, { ...base, waited: false }), { state: 'waiting', pays: 0, you: 60000 }));
test('Star: limit follows the band, co-pay only when it applies', () => {
  assert.equal(estimate(star, base).pays, 40000);
  assert.equal(estimate(star, { ...base, copayApplies: true }).pays, 32000);
  assert.equal(estimate(star, { ...base, sum: 300000 }).pays, 25000);
});
test('a band the policy does not list is unknown, never guessed', () => assert.equal(estimate(star, { ...base, sum: 700000 }).state, 'unknown'));
test('Indian digit grouping', () => assert.equal(inr(1234567), '₹12,34,567'));

// All rupee arithmetic lives here. No AI output is trusted for sums.
export const inr = (n) => '₹' + Math.round(n).toLocaleString('en-IN');

export function limitFor(policy, sum) {
  const rule = policy.bands.length ? policy.bands.find((b) => b.sum === sum) : policy.rule;
  if (!rule) return null;
  const caps = [sum];
  if (rule.pct) caps.push((sum * rule.pct) / 100);
  if (rule.amount) caps.push(rule.amount);
  return { cap: Math.min(...caps), rule };
}

export function estimate(policy, { quote, sum, waited, copayApplies }) {
  if (policy.wait && !waited) return { state: 'waiting', pays: 0, you: quote };
  const limit = limitFor(policy, sum);
  if (!limit) return { state: 'unknown' };
  const allowed = Math.min(quote, limit.cap);
  const c = policy.copay;
  const pct = c.pct && (c.who === 'everyone' || copayApplies) ? c.pct : 0;
  const copay = Math.round((allowed * pct) / 100);
  const pays = Math.round(allowed) - copay;
  return { state: quote > limit.cap ? 'limited' : 'covered', cap: limit.cap, rule: limit.rule, allowed, pct, copay, pays, you: quote - pays };
}

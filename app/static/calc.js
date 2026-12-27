// All rupee arithmetic lives here. No AI output is trusted for sums.
export const inr = (n) => '₹' + Math.round(n).toLocaleString('en-IN');

// The cap a limits table sets for this sum insured. null: the table has no row for it.
export function capFor(table, sum) {
  const rule = table.bands.length ? table.bands.find((b) => b.sum === sum) : table.rule;
  if (!rule) return null;
  const caps = [];
  if (rule.pct) caps.push((sum * rule.pct) / 100);
  if (rule.amount) caps.push(rule.amount);
  return { cap: Math.min(...caps), rule };
}

export function estimate(policy, { treatment, quote, sum, waited, copayApplies, rent, nights }) {
  const wait = policy.waits[treatment] ?? null;
  if (treatment === 'maternity') return policy.maternity?.status === 'excluded' ? { state: 'excluded', pays: 0, you: quote } : { state: 'unknown' };
  if (wait && !waited) return { state: 'waiting', pays: 0, you: quote };

  const table = policy.limits[treatment];
  const limit = table ? capFor(table, sum) : null;
  // Cataract nearly always has its own limit, so a missing one means we failed to read it.
  if ((table || treatment === 'cataract') && !limit) return { state: 'unknown' };
  const cap = Math.min(sum, limit?.cap ?? sum);

  // A pricier room cuts the rest of the bill in the same proportion. Medicines are exempt in the
  // wordings we read, but a quote doesn't split them out, so this is the cautious end.
  let payable = quote, room = null;
  if (treatment !== 'cataract') {
    const found = policy.room ? capFor(policy.room, sum) : null;
    room = { cap: found?.cap ?? null, rule: found?.rule ?? null, cut: 0 };
    if (found && rent > found.cap) {
      const roomBill = Math.min(quote, rent * nights);
      const ratio = found.cap / rent;
      payable = roomBill * ratio + (quote - roomBill) * (policy.room.proportionate ? ratio : 1);
      room.cut = Math.round(quote - payable);
    }
  }
  const allowed = Math.round(Math.min(payable, cap));
  const c = policy.copay;
  const pct = c.pct && (c.who === 'everyone' || copayApplies) ? c.pct : 0;
  const copay = Math.round((allowed * pct) / 100);
  const pays = allowed - copay;
  return { state: payable > cap || room?.cut ? 'limited' : 'covered', cap, limit, room, allowed, pct, copay, pays, you: quote - pays };
}

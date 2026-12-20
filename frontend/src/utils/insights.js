/**
 * insights.js — The numbers behind the Dashboard's "pasado / presente / futuro".
 *
 * Pure functions over the transactions list (no React, no requests) so each
 * calculation is easy to read and reason about on its own.
 *
 * Vocabulary used across the Dashboard:
 *   income            everything that came in (salary, primas, retanqueos, retiros...)
 *   ownIncome         income minus money that isn't really earned: borrowed money
 *                     ("Préstamos recibidos") and money taken out of your own
 *                     savings ("Retiros de ahorro") — used for savings rate and
 *                     projections, because neither is recurring income
 *   expense           everything that went out
 *   fixed / variable  fixed = subscriptions, debt installments, gastos fijos
 *                     (known from day 1); variable = everything else
 *   savingsTransfers  expenses in a savings category ("Ahorro…"): money moved to
 *                     savings is an expense for the cash flow but it IS saved
 *   saved             ownIncome − consumption (expense − savingsTransfers): what you
 *                     earned and didn't consume. Withdrawing savings to spend them
 *                     lowers it, as it should.
 */

import { filterTxns } from '../data/seed.js';

export const LOANS_CATEGORY = 'Préstamos recibidos';
export const SAVINGS_WITHDRAWAL_CATEGORY = 'Retiros de ahorro';

const isSavingsCategory = (name = '') => /ahorro/i.test(name);
const sum = (list, pick) => list.reduce((s, x) => s + pick(x), 0);

/** (2026, 1) shifted by -2 → { year: 2025, month: 11 } */
export function shiftMonth(year, month, delta) {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

/** Totals for one month, for the people selected in the view. */
export function monthTotals(transactions, userFilter, year, month, categories = []) {
  const txns = filterTxns(transactions, userFilter, year, month);
  const catName = (t) => categories.find(c => c.id === t.categoryId)?.name ?? t.category ?? '';

  const incomeTx  = txns.filter(t => t.type === 'income');
  const expenseTx = txns.filter(t => t.type === 'expense');

  const income   = sum(incomeTx, t => t.amount);
  const loans    = sum(incomeTx.filter(t => catName(t) === LOANS_CATEGORY), t => t.amount);
  const withdrawals = sum(incomeTx.filter(t => catName(t) === SAVINGS_WITHDRAWAL_CATEGORY), t => t.amount);
  const ownIncome = income - loans - withdrawals;
  const expense  = sum(expenseTx, t => t.amount);
  const fixed    = sum(expenseTx.filter(t => t.subscriptionId || t.debtId || t.recurringExpenseId), t => t.amount);
  const savingsTransfers = sum(expenseTx.filter(t => isSavingsCategory(catName(t))), t => t.amount);
  const balance  = income - expense;
  const saved    = ownIncome - (expense - savingsTransfers);

  return {
    year, month, count: txns.length,
    income, loans, withdrawals, ownIncome,
    expense, fixed, variable: expense - fixed,
    savingsTransfers, balance, saved,
    savingsRate: ownIncome > 0 ? saved / ownIncome : null,
  };
}

/** The `count` months ending at (year, month), oldest first. */
export function lastMonths(transactions, userFilter, year, month, count, categories) {
  return Array.from({ length: count }, (_, i) => {
    const m = shiftMonth(year, month, i - (count - 1));
    return monthTotals(transactions, userFilter, m.year, m.month, categories);
  });
}

/**
 * Month-end projection. Fixed costs are already booked in full on day 1, so only
 * the variable part is extrapolated by the pace so far — extrapolating the total
 * would wildly overstate the estimate early in the month.
 */
export function projectMonthEnd({ fixed, variable }, day, daysInMonth) {
  return fixed + (variable / Math.max(day, 1)) * daysInMonth;
}

/**
 * Categories whose spending changed the most: average of the last 3 complete
 * months vs. the 3 months before those. Ignores small changes (< $50.000 or < 15%).
 */
export function categoryShifts(transactions, userFilter, year, month, categories) {
  const window = (startDelta) => {
    const totals = {};
    for (let i = 0; i < 3; i += 1) {
      const m = shiftMonth(year, month, startDelta - i);
      filterTxns(transactions, userFilter, m.year, m.month)
        .filter(t => t.type === 'expense')
        .forEach(t => { totals[t.categoryId] = (totals[t.categoryId] ?? 0) + t.amount / 3; });
    }
    return totals;
  };
  const recent = window(-1);   // previous 3 complete months
  const before = window(-4);   // the 3 months before those

  return Object.keys({ ...recent, ...before })
    .map(id => {
      const cat = categories.find(c => c.id === id) ?? { name: 'Otra', icon: '📦', color: '#94a3b8' };
      const r = recent[id] ?? 0;
      const b = before[id] ?? 0;
      return { id, name: cat.name, icon: cat.icon, color: cat.color, recent: r, before: b, delta: r - b,
               pct: b > 0 ? (r - b) / b : null };
    })
    .filter(c => Math.abs(c.delta) >= 50_000 && (c.pct === null || Math.abs(c.pct) >= 0.15))
    .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
}

/**
 * When will this debt be paid off if the current installment keeps going?
 *   { months, date }   estimated payoff
 *   { noPayment }      no installment configured
 *   { never }          the installment doesn't even cover the monthly interest
 * Uses the standard amortization formula with the effective annual rate (EA).
 */
export function debtPayoff(debt, today = new Date()) {
  const balance = debt.pending_amount ?? 0;
  if (balance <= 0) return { months: 0, date: today };
  const payment = (debt.installment_amount ?? 0) + (debt.payment_day_2 ? (debt.installment_amount_2 ?? debt.installment_amount ?? 0) : 0);
  if (!payment) return { noPayment: true };

  const r = debt.annual_rate ? (1 + debt.annual_rate / 100) ** (1 / 12) - 1 : 0;
  let months;
  if (r === 0) {
    months = Math.ceil(balance / payment);
  } else {
    if (payment <= balance * r) return { never: true };
    months = Math.ceil(-Math.log(1 - (r * balance) / payment) / Math.log(1 + r));
  }
  const date = new Date(today.getFullYear(), today.getMonth() + months, 1);
  return { months, date };
}

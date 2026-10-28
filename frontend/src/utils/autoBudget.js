/**
 * autoBudget.js — Shared math for "automatic" budget contributions that come
 * from subscriptions, recurring expenses and auto-pay debts, instead of a
 * manually entered amount in the `budget` table.
 *
 * WHY THIS FILE EXISTS: Budget.jsx and Dashboard.jsx both need to show the
 * exact same "total presupuestado" for the month. Before this file existed,
 * each page computed it independently — Budget.jsx added subscriptions AND
 * auto-pay debt installments on top of the manual budget, but Dashboard.jsx
 * only added subscriptions. That's why the Dashboard total was consistently
 * ~4M COP lower: it was silently missing every auto-pay debt's installment.
 * Centralizing the math here means there's only one place that can be wrong.
 */

/**
 * @param {object} params
 * @param {Array}  params.subscriptions       - from AppContext
 * @param {Array}  params.recurringExpenses    - from AppContext ("gastos fijos" with no fixed date)
 * @param {Array}  params.debts                - from AppContext (needs .auto_pay, .installment_amount, etc.)
 * @param {Array}  params.categories           - from AppContext (needs .subcategories for debt lookup)
 * @param {string} params.userFilter           - 'all' or a user id
 * @param {number} [params.year]               - used to gate auto-pay debts to months after they were created
 * @param {number} [params.month]
 * @param {string} [params.subsCategoryId]     - id of the dedicated "Suscripciones" category, if any
 * @param {string} [params.recurringCategoryId] - id of the dedicated "Gastos varios" fallback category, if any
 */
export function computeAutoBudgetExtras({
  subscriptions = [],
  recurringExpenses = [],
  debts = [],
  categories = [],
  userFilter = 'all',
  year = null,
  month = null,
  subsCategoryId = null,
}) {
  const belongsToView = (ownerId) => userFilter === 'all' || !ownerId || ownerId === userFilter;

  // ── Subscriptions filed under the dedicated "Suscripciones" category ──────
  // Their amount IS the whole budget for that category (no manual row needed).
  const subsAmountForView = subscriptions
    .filter(s => subsCategoryId && s.category_id === subsCategoryId)
    .filter(s => belongsToView(s.user_id))
    .reduce((sum, s) => sum + s.amount, 0);

  // ── Subscriptions billed to a different category (e.g. Netflix under
  // "Entretenimiento") — added ON TOP of that category's manual budget,
  // because the manually entered number doesn't already include them. ──────
  const customSubAmountByCategory = {};
  subscriptions
    .filter(s => !subsCategoryId || s.category_id !== subsCategoryId)
    .forEach(s => {
      if (!s.category_id || !belongsToView(s.user_id)) return;
      customSubAmountByCategory[s.category_id] = (customSubAmountByCategory[s.category_id] || 0) + s.amount;
    });
  const totalCustomSubsForView = Object.values(customSubAmountByCategory).reduce((s, v) => s + v, 0);

  // ── Recurring expenses ("gastos fijos" with no fixed date) — always added
  // on top of whatever category they're filed under, same logic as custom subs.
  const recurringAmountByCategory = {};
  recurringExpenses.forEach(r => {
    if (!r.category_id || !belongsToView(r.user_id)) return;
    recurringAmountByCategory[r.category_id] = (recurringAmountByCategory[r.category_id] || 0) + r.amount;
  });
  const totalRecurringForView = Object.values(recurringAmountByCategory).reduce((s, v) => s + v, 0);

  // ── Auto-pay debts: the monthly installment(s) count as budget for whatever
  // category their linked subcategory lives under (normally "Finanzas y deudas").
  const subToCat = {};
  categories.forEach(cat => (cat.subcategories || []).forEach(sub => { subToCat[sub.id] = cat.id; }));

  const debtBudgetByCategory = {};
  debts.forEach(debt => {
    if (!debt.auto_pay || debt.status !== 'active' || !debt.installment_amount) return;
    if (debt.pending_amount <= 0) return;
    if (!belongsToView(debt.user_id)) return;

    // Only apply from the month the debt was created — avoids inflating past
    // months that were already budgeted manually before auto-pay existed.
    if (debt.created_at && year != null && month != null) {
      const created = new Date(debt.created_at);
      const createdYear  = created.getFullYear();
      const createdMonth = created.getMonth() + 1;
      if (year < createdYear || (year === createdYear && month < createdMonth)) return;
    }

    const monthly = debt.installment_amount +
      (debt.payment_day_2 ? (debt.installment_amount_2 || debt.installment_amount) : 0);

    const catId = debt.subcategory_id ? subToCat[debt.subcategory_id] : null;
    if (catId) debtBudgetByCategory[catId] = (debtBudgetByCategory[catId] || 0) + monthly;
  });
  const totalDebtBudgetForView = Object.values(debtBudgetByCategory).reduce((s, v) => s + v, 0);

  return {
    subsAmountForView,
    customSubAmountByCategory,
    totalCustomSubsForView,
    recurringAmountByCategory,
    totalRecurringForView,
    debtBudgetByCategory,
    totalDebtBudgetForView,
    // Grand total of everything that's NOT a manually entered budget row.
    totalExtra: subsAmountForView + totalCustomSubsForView + totalRecurringForView + totalDebtBudgetForView,
  };
}

/** Extra auto-budget amount for one specific category (excludes the dedicated
 * "Suscripciones" category, which is handled as its own total via subsAmountForView). */
export function extraForCategory(extras, categoryId) {
  return (extras.customSubAmountByCategory[categoryId] || 0)
       + (extras.recurringAmountByCategory[categoryId] || 0)
       + (extras.debtBudgetByCategory[categoryId] || 0);
}

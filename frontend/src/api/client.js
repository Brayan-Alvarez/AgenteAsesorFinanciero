/**
 * client.js — Centralized API client for the AgenteAsesorFinanciero backend.
 *
 * This is the ONLY file that should import axios or make HTTP requests.
 * All other components should import and call the functions exported here.
 *
 * Base URL is read from the VITE_API_URL environment variable (set in .env),
 * with a fallback to localhost:8000 for safety.
 */

import axios from "axios";

const BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

const api = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
});

// ── Session token ─────────────────────────────────────────────────────────────
// The backend answers 401 to every data endpoint without a valid token. The token
// lives in localStorage so the session survives page reloads (30 days). Storage
// can be unavailable (private mode, blocked site data) — then the session simply
// lasts until the tab is closed.

const TOKEN_KEY = "finanzas.session";
let memoryToken = null;

export const session = {
  get() {
    try { return localStorage.getItem(TOKEN_KEY) ?? memoryToken; } catch { return memoryToken; }
  },
  set(token) {
    memoryToken = token;
    try { localStorage.setItem(TOKEN_KEY, token); } catch { /* memory only */ }
  },
  clear() {
    memoryToken = null;
    try { localStorage.removeItem(TOKEN_KEY); } catch { /* nothing stored */ }
  },
};

api.interceptors.request.use((config) => {
  const token = session.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// An expired/invalid session anywhere → tell the app to show the sign-in screen.
// (Login itself also answers 401 for a wrong password; that one is handled by the form.)
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url ?? "";
    if (error.response?.status === 401 && !url.includes("/api/auth/login")) {
      session.clear();
      window.dispatchEvent(new Event("auth:expired"));
    }
    return Promise.reject(error);
  },
);

/** The backend's user-facing message for a failed request, or a generic one. */
export function errorMessage(error, fallback = "No pudimos completar la acción. Revisa tu conexión e inténtalo de nuevo.") {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail?.message) return detail.message;
  if (Array.isArray(detail)) return "Revisa los datos del formulario.";
  return fallback;
}

// ── Auth + account ────────────────────────────────────────────────────────────

export async function login(username, password) {
  const response = await api.post("/api/auth/login", { username, password: password || null });
  return response.data; // { token, me }
}

export async function register(data) {
  const response = await api.post("/api/auth/register", data);
  return response.data; // { token, me }
}

export async function getMe() {
  const response = await api.get("/api/auth/me");
  return response.data;
}

export async function updateProfile(data) {
  const response = await api.put("/api/auth/me", data);
  return response.data;
}

export async function changePassword(currentPassword, newPassword) {
  const response = await api.put("/api/auth/me/password", {
    current_password: currentPassword || null,
    new_password: newPassword || null,
  });
  return response.data;
}

export async function markTutorialSeen(key) {
  const response = await api.post("/api/auth/me/tutorials", { key });
  return response.data;
}

// ── Group (household) ─────────────────────────────────────────────────────────

export async function setShare(viewerId, allowed) {
  const response = await api.put("/api/household/shares", { viewer_id: viewerId, allowed });
  return response.data;
}

export async function renameHousehold(name) {
  const response = await api.put("/api/household", { name });
  return response.data;
}

export async function regenerateInviteCode() {
  const response = await api.post("/api/household/invite-code");
  return response.data;
}

export async function setMemberRole(memberId, role) {
  const response = await api.put(`/api/household/members/${memberId}/role`, { role });
  return response.data;
}

export async function resetMemberPassword(memberId) {
  const response = await api.post(`/api/household/members/${memberId}/reset-password`);
  return response.data;
}

export async function removeMember(memberId) {
  const response = await api.delete(`/api/household/members/${memberId}`);
  return response.data;
}

// ── Chat ─────────────────────────────────────────────────────────────────────

// viewUserId: answer only about this person; null = everyone whose data you can see
export async function sendMessage(message, history = [], viewUserId = null) {
  const response = await api.post("/api/chat", { message, history, view_user_id: viewUserId });
  return response.data;
}

// ── Supabase — Users ──────────────────────────────────────────────────────────

export async function getUsers() {
  const response = await api.get("/api/users");
  return response.data;
}

// ── Supabase — Categories ─────────────────────────────────────────────────────

export async function getCategories({ includeInactive = false } = {}) {
  const params = includeInactive ? { include_inactive: true } : {};
  const response = await api.get("/api/categories", { params });
  return response.data;
}

export async function createCategory(data) {
  const response = await api.post("/api/categories", data);
  return response.data;
}

export async function updateCategory(id, data) {
  const response = await api.put(`/api/categories/${id}`, data);
  return response.data;
}

export async function deleteCategory(id) {
  await api.delete(`/api/categories/${id}`);
}

export async function createSubcategory(categoryId, data) {
  const response = await api.post(`/api/categories/${categoryId}/subcategories`, data);
  return response.data;
}

export async function deleteSubcategory(id) {
  await api.delete(`/api/subcategories/${id}`);
}

// ── Supabase — Budget ─────────────────────────────────────────────────────────

export async function getBudgetSupabase(year, month, userId = null) {
  const params = { year, month };
  if (userId) params.user_id = userId;
  const response = await api.get("/api/budget/supabase", { params });
  return response.data;
}

export async function upsertBudget(data) {
  const response = await api.post("/api/budget/supabase", data);
  return response.data;
}

export async function deleteBudget(id) {
  await api.delete(`/api/budget/supabase/${id}`);
}

export async function getBudgetHistory(categoryId, userId) {
  const response = await api.get("/api/budget/history", {
    params: { category_id: categoryId, user_id: userId },
  });
  return response.data;
}

// ── Supabase — Transactions ───────────────────────────────────────────────────

export async function getTransactionsDb(params = {}) {
  const response = await api.get("/api/transactions/db", { params });
  return response.data;
}

export async function createTransactionDb(data) {
  const response = await api.post("/api/transactions/db", data);
  return response.data;
}

export async function updateTransactionDb(id, data) {
  const response = await api.put(`/api/transactions/db/${id}`, data);
  return response.data;
}

export async function deleteTransactionDb(id) {
  await api.delete(`/api/transactions/db/${id}`);
}

export async function migrateCategory(fromCategoryId, toCategoryId, toSubcategoryId = null) {
  const response = await api.post('/api/transactions/db/migrate-category', {
    from_category_id: fromCategoryId,
    to_category_id:   toCategoryId,
    to_subcategory_id: toSubcategoryId,
  });
  return response.data; // { migrated: N }
}

// ── Supabase — Summary (Dashboard aggregates) ─────────────────────────────────

export async function getBudgetSummary(year, month, userId = null) {
  const params = { year, month };
  if (userId) params.user_id = userId;
  const response = await api.get("/api/summary/budget", { params });
  return response.data;
}

export async function getTrendSummary(year, userId = null) {
  const params = { year };
  if (userId) params.user_id = userId;
  const response = await api.get("/api/summary/trend", { params });
  return response.data;
}

export async function getExpensesSummary(year, month, userId = null) {
  const params = { year, month };
  if (userId) params.user_id = userId;
  const response = await api.get("/api/summary/expenses", { params });
  return response.data;
}

// ── Supabase — Debts ──────────────────────────────────────────────────────────

export async function getDebts(userId = null) {
  const params = {};
  if (userId) params.user_id = userId;
  const response = await api.get("/api/debts", { params });
  return response.data;
}

export async function createDebt(data) {
  const response = await api.post("/api/debts", data);
  return response.data;
}

export async function updateDebt(id, data) {
  const response = await api.put(`/api/debts/${id}`, data);
  return response.data;
}

export async function deleteDebt(id) {
  await api.delete(`/api/debts/${id}`);
}

export async function addDebtPayment(debtId, data) {
  const response = await api.post(`/api/debts/${debtId}/payments`, data);
  return response.data;
}

export async function deleteDebtPayment(paymentId) {
  await api.delete(`/api/debt-payments/${paymentId}`);
}

// "Retanqueo" — borrow more money on an existing debt (raises its balance)
export async function addDebtDisbursement(debtId, data) {
  const response = await api.post(`/api/debts/${debtId}/disbursements`, data);
  return response.data;
}

export async function deleteDebtDisbursement(disbursementId) {
  await api.delete(`/api/debt-disbursements/${disbursementId}`);
}

export async function processDebtInstallments(year, month) {
  const response = await api.post('/api/debts/process', null, { params: { year, month } });
  return response.data;
}

// ── Supabase — Subscriptions ──────────────────────────────────────────────────

export async function getSubscriptions({ userId = null, includeInactive = false } = {}) {
  const params = {};
  if (userId) params.user_id = userId;
  if (includeInactive) params.include_inactive = true;
  const response = await api.get('/api/subscriptions', { params });
  return response.data;
}

export async function createSubscription(data) {
  const response = await api.post('/api/subscriptions', data);
  return response.data;
}

export async function updateSubscription(id, data) {
  const response = await api.put(`/api/subscriptions/${id}`, data);
  return response.data;
}

export async function cancelSubscription(id) {
  const response = await api.delete(`/api/subscriptions/${id}`);
  return response.data;
}

export async function processSubscriptions(year, month) {
  const response = await api.post('/api/subscriptions/process', null, {
    params: { year, month },
  });
  return response.data; // { created: N }
}

// ── Supabase — Recurring expenses ("gastos fijos" with no fixed date) ─────────

export async function getRecurringExpenses({ userId = null, includeInactive = false } = {}) {
  const params = {};
  if (userId) params.user_id = userId;
  if (includeInactive) params.include_inactive = true;
  const response = await api.get('/api/recurring-expenses', { params });
  return response.data;
}

export async function createRecurringExpense(data) {
  const response = await api.post('/api/recurring-expenses', data);
  return response.data;
}

export async function updateRecurringExpense(id, data) {
  const response = await api.put(`/api/recurring-expenses/${id}`, data);
  return response.data;
}

export async function cancelRecurringExpense(id) {
  const response = await api.delete(`/api/recurring-expenses/${id}`);
  return response.data;
}

export async function processRecurringExpenses(year, month) {
  const response = await api.post('/api/recurring-expenses/process', null, {
    params: { year, month },
  });
  return response.data; // { created: N }
}

// ── Supabase — Income ─────────────────────────────────────────────────────────

export async function getIncome(year, month, userId = null) {
  const params = { year, month };
  if (userId) params.user_id = userId;
  const response = await api.get('/api/income', { params });
  return response.data;
}

export async function upsertIncome(data) {
  const response = await api.post('/api/income', data);
  return response.data;
}

export async function getIncomeHistory(userId) {
  const response = await api.get('/api/income/history', { params: { user_id: userId } });
  return response.data;
}

export async function generateIncomeTransactions(year, month) {
  const response = await api.post('/api/income/generate', null, { params: { year, month } });
  return response.data;
}

export async function seedIncomeHistory() {
  const response = await api.post('/api/income/seed-history');
  return response.data;
}

// ── Primas ────────────────────────────────────────────────────────────────────

export async function getPrimas(userId = null) {
  const params = userId ? { user_id: userId } : {};
  const response = await api.get('/api/primas', { params });
  return response.data;
}

export async function createPrima(data) {
  const response = await api.post('/api/primas', data);
  return response.data;
}

export async function updatePrima(id, data) {
  const response = await api.put(`/api/primas/${id}`, data);
  return response.data;
}

export async function deletePrima(id) {
  await api.delete(`/api/primas/${id}`);
}

export async function processPrimas(year, month) {
  const response = await api.post('/api/primas/process', null, { params: { year, month } });
  return response.data;
}

// ── Statement imports ("Extractos") ───────────────────────────────────────────

// Uploads the PDF and returns a preview (nothing is saved yet).
// Errors come back as 422 with detail = { code, message } — e.g. code
// "password_required" means the PDF is encrypted and needs its password.
export async function parseStatement(file, userId, password = null) {
  const form = new FormData();
  form.append('file', file);
  form.append('user_id', userId);
  if (password) form.append('password', password);
  const response = await api.post('/api/imports/parse', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return response.data;
}

export async function commitImport(payload) {
  const response = await api.post('/api/imports', payload);
  return response.data;
}

export async function getImports(userId = null) {
  const params = userId ? { user_id: userId } : {};
  const response = await api.get('/api/imports', { params });
  return response.data;
}

export async function getImport(id) {
  const response = await api.get(`/api/imports/${id}`);
  return response.data;
}

export async function deleteImport(id) {
  await api.delete(`/api/imports/${id}`);
}

// items: [{ id, description?, category_id?, subcategory_id? }] — confirms them
// (clears "por categorizar") and teaches the app the merchant → category rule.
export async function reviewImportedTransactions(items) {
  const response = await api.post('/api/imports/review', { items });
  return response.data;
}

// ── Savings products (CDT, fondos, bolsillos) ─────────────────────────────────

export async function getSavings({ includeClosed = false } = {}) {
  const response = await api.get('/api/savings', { params: includeClosed ? { include_closed: true } : {} });
  return response.data;
}

export async function createSavings(data) {
  const response = await api.post('/api/savings', data);
  return response.data;
}

export async function updateSavings(id, data) {
  const response = await api.put(`/api/savings/${id}`, data);
  return response.data;
}

export async function deleteSavings(id) {
  await api.delete(`/api/savings/${id}`);
}

// type: 'deposit' | 'withdrawal'; recordTransaction: also count it in the month's movements
export async function addSavingsMovement(id, data) {
  const response = await api.post(`/api/savings/${id}/movements`, data);
  return response.data;
}

export async function updateSavingsBalance(id, data) {
  const response = await api.post(`/api/savings/${id}/balance`, data);
  return response.data;
}

export async function deleteSavingsMovement(movementId) {
  await api.delete(`/api/savings-movements/${movementId}`);
}

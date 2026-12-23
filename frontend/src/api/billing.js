import api from "./client";

export function formatVnd(value) {
  return `${new Intl.NumberFormat("vi-VN").format(value ?? 0)}đ`;
}

export function billingErrorMessage(error, fallback = "Có lỗi xảy ra, thử lại sau nhé.") {
  const detail = error?.response?.data?.detail;
  if (detail && typeof detail === "object") return detail.message ?? fallback;
  if (typeof detail === "string") return detail;
  return fallback;
}

function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(
      ([, value]) => value !== undefined && value !== null && value !== "",
    ),
  );
}

export async function fetchPremiumPlans(audience) {
  const { data } = await api.get("/premium/plans", {
    params: cleanParams({ audience }),
  });
  return data;
}

export async function fetchPremiumMe() {
  const { data } = await api.get("/premium/me");
  return data;
}

export async function fetchWallet() {
  const { data } = await api.get("/wallet");
  return data;
}

export async function createTopupOrder(amountVnd) {
  const { data } = await api.post("/wallet/topup-orders", {
    amount_vnd: amountVnd,
    idempotency_key: `web-${Date.now()}-${Math.random().toString(36).slice(2)}`,
  });
  return data;
}

export async function mockConfirmOrder(orderId, outcome) {
  const { data } = await api.post(
    `/wallet/topup-orders/${orderId}/mock-confirm`,
    { outcome },
  );
  return data;
}

export async function fetchTopupOrders(params = {}) {
  const { data } = await api.get("/wallet/topup-orders", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchWalletTransactions(params = {}) {
  const { data } = await api.get("/wallet/transactions", {
    params: cleanParams(params),
  });
  return data;
}

export async function purchasePlan(planSlug, autoRenew = false) {
  const { data } = await api.post("/premium/purchase", {
    plan_slug: planSlug,
    auto_renew: autoRenew,
    idempotency_key: `web-${Date.now()}-${Math.random().toString(36).slice(2)}`,
  });
  return data;
}

export async function cancelAutoRenew() {
  const { data } = await api.post("/premium/cancel-auto-renew");
  return data;
}

export async function fetchSubscriptions(params = {}) {
  const { data } = await api.get("/premium/subscriptions", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchSavedSearches() {
  const { data } = await api.get("/candidate/saved-searches");
  return data;
}

export async function createSavedSearch(payload) {
  const { data } = await api.post("/candidate/saved-searches", payload);
  return data;
}

export async function updateSavedSearch(id, payload) {
  const { data } = await api.patch(`/candidate/saved-searches/${id}`, payload);
  return data;
}

export async function deleteSavedSearch(id) {
  await api.delete(`/candidate/saved-searches/${id}`);
}

export async function fetchRecommendedJobs(params = {}) {
  const { data } = await api.get("/candidate/recommended-jobs", {
    params: cleanParams(params),
  });
  return data;
}

export async function boostJob(jobId) {
  const { data } = await api.post(`/company/jobs/${jobId}/boost`);
  return data;
}

// Admin billing
export async function fetchAdminBillingSummary() {
  const { data } = await api.get("/admin/billing/summary");
  return data;
}
export async function fetchAdminBillingOrders(params = {}) {
  const { data } = await api.get("/admin/billing/orders", { params: cleanParams(params) });
  return data;
}
export async function fetchAdminBillingSubscriptions(params = {}) {
  const { data } = await api.get("/admin/billing/subscriptions", { params: cleanParams(params) });
  return data;
}
export async function fetchAdminBillingWallets(params = {}) {
  const { data } = await api.get("/admin/billing/wallets", { params: cleanParams(params) });
  return data;
}
export async function fetchAdminBillingTransactions(params = {}) {
  const { data } = await api.get("/admin/billing/transactions", { params: cleanParams(params) });
  return data;
}
export async function fetchAdminBillingPlans() {
  const { data } = await api.get("/admin/billing/plans");
  return data;
}
export async function adjustAdminWallet(payload) {
  const { data } = await api.post("/admin/billing/wallets/adjust", payload);
  return data;
}
export async function cancelAdminSubscription(id, refund) {
  const { data } = await api.post(
    `/admin/billing/subscriptions/${id}/cancel`,
    null,
    { params: { refund } },
  );
  return data;
}
export async function updateAdminPlan(id, payload) {
  const { data } = await api.patch(`/admin/billing/plans/${id}`, payload);
  return data;
}

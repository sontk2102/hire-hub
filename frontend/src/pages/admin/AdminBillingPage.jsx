import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  adjustAdminWallet,
  billingErrorMessage,
  cancelAdminSubscription,
  fetchAdminBillingOrders,
  fetchAdminBillingPlans,
  fetchAdminBillingSubscriptions,
  fetchAdminBillingSummary,
  fetchAdminBillingTransactions,
  fetchAdminBillingWallets,
  formatVnd,
  updateAdminPlan,
} from "../../api/billing";
import { useAuth } from "../../features/auth/AuthContext";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm";

function Section({ title, children }) {
  return (
    <section className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
      <h2 className="text-lg font-bold">{title}</h2>
      {children}
    </section>
  );
}

export default function AdminBillingPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [adjust, setAdjust] = useState({ user_id: "", amount_vnd: "", reason: "" });
  const [planEdits, setPlanEdits] = useState({});

  const canView = hasPermission("billing.view");
  const canManage = hasPermission("billing.manage");
  const canPlans = hasPermission("plans.manage");

  const summaryQuery = useQuery({
    queryKey: ["admin-billing-summary"],
    queryFn: fetchAdminBillingSummary,
    enabled: canView,
  });
  const ordersQuery = useQuery({
    queryKey: ["admin-billing-orders", search],
    queryFn: () => fetchAdminBillingOrders({ search, page_size: 10 }),
    enabled: canView,
  });
  const subsQuery = useQuery({
    queryKey: ["admin-billing-subscriptions", search],
    queryFn: () => fetchAdminBillingSubscriptions({ search, page_size: 10 }),
    enabled: canView,
  });
  const walletsQuery = useQuery({
    queryKey: ["admin-billing-wallets", search],
    queryFn: () => fetchAdminBillingWallets({ search, page_size: 10 }),
    enabled: canView,
  });
  const txQuery = useQuery({
    queryKey: ["admin-billing-transactions", search],
    queryFn: () => fetchAdminBillingTransactions({ search, page_size: 10 }),
    enabled: canView,
  });
  const plansQuery = useQuery({
    queryKey: ["admin-billing-plans"],
    queryFn: fetchAdminBillingPlans,
    enabled: canView,
  });

  function invalidate() {
    for (const key of [
      "admin-billing-summary", "admin-billing-orders",
      "admin-billing-subscriptions", "admin-billing-wallets",
      "admin-billing-transactions", "admin-billing-plans",
    ]) {
      queryClient.invalidateQueries({ queryKey: [key] });
    }
  }

  const adjustMutation = useMutation({
    mutationFn: () =>
      adjustAdminWallet({
        user_id: Number(adjust.user_id),
        amount_vnd: Number(adjust.amount_vnd),
        reason: adjust.reason,
      }),
    onSuccess: () => {
      setAdjust({ user_id: "", amount_vnd: "", reason: "" });
      invalidate();
    },
  });
  const cancelMutation = useMutation({
    mutationFn: ({ id, refund }) => cancelAdminSubscription(id, refund),
    onSuccess: invalidate,
  });
  const planMutation = useMutation({
    mutationFn: ({ id, payload }) => updateAdminPlan(id, payload),
    onSuccess: invalidate,
  });

  if (!canView) {
    return (
      <section className="rounded-3xl bg-white p-8 text-center shadow-sm">
        <h1 className="text-2xl font-bold">Thanh toán & Premium</h1>
        <p className="mt-2 text-slate-600">
          Bạn chưa được cấp quyền <code>billing.view</code> để xem khu vực này.
        </p>
      </section>
    );
  }

  const summary = summaryQuery.data;

  return (
    <section>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">Thanh toán & Premium</h1>
          <p className="mt-2 text-slate-600">
            Ví, đơn nạp, subscription và gói Premium của người dùng.
          </p>
        </div>
        {summary?.is_mock && (
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
            Provider mock — doanh thu giả lập, chưa thu tiền thật
          </span>
        )}
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          ["Doanh thu mock", summary ? formatVnd(summary.mock_revenue_vnd) : "…"],
          ["Đơn đã thanh toán", summary?.paid_orders ?? "…"],
          ["Đơn chờ", summary?.pending_orders ?? "…"],
          ["Subscription hiệu lực", summary?.active_subscriptions ?? "…"],
          ["Tổng số dư ví", summary ? formatVnd(summary.total_wallet_balance_vnd) : "…"],
        ].map(([label, value]) => (
          <div key={label} className="rounded-3xl bg-white p-4 shadow-sm">
            <p className="text-sm text-slate-500">{label}</p>
            <p className="mt-1 break-words text-xl font-bold">{value}</p>
          </div>
        ))}
      </div>

      <label className="mt-6 block max-w-md text-sm font-medium">
        Tìm theo email người dùng
        <input
          className={`${inputClass} mt-1`}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="user@example.com"
        />
      </label>

      {canManage && (
        <Section title="Điều chỉnh ví (có ghi nhật ký)">
          <div className="mt-4 grid gap-3 sm:grid-cols-4">
            <label className="text-sm font-medium">
              User ID
              <input
                type="number" min="1" className={`${inputClass} mt-1`}
                value={adjust.user_id}
                onChange={(e) => setAdjust({ ...adjust, user_id: e.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Số tiền (+ cộng / − trừ)
              <input
                type="number" step="1000" className={`${inputClass} mt-1`}
                value={adjust.amount_vnd}
                onChange={(e) => setAdjust({ ...adjust, amount_vnd: e.target.value })}
                placeholder="50000 hoặc -50000"
              />
            </label>
            <label className="text-sm font-medium sm:col-span-2">
              Lý do
              <input
                className={`${inputClass} mt-1`}
                value={adjust.reason}
                onChange={(e) => setAdjust({ ...adjust, reason: e.target.value })}
                placeholder="Bồi hoàn sự cố, khuyến mãi..."
              />
            </label>
          </div>
          {adjustMutation.isError && (
            <p className="mt-3 text-sm text-red-600">
              {billingErrorMessage(adjustMutation.error)}
            </p>
          )}
          {adjustMutation.isSuccess && (
            <p className="mt-3 text-sm text-emerald-700">Đã điều chỉnh ví.</p>
          )}
          <button
            onClick={() => {
              if (window.confirm("Xác nhận điều chỉnh ví? Thao tác sẽ ghi vào nhật ký quản trị.")) {
                adjustMutation.mutate();
              }
            }}
            disabled={adjustMutation.isPending || !adjust.user_id || !adjust.amount_vnd || adjust.reason.length < 3}
            className="mt-4 min-h-11 rounded-lg bg-indigo-600 px-4 py-2.5 font-medium text-white disabled:opacity-50"
          >
            Điều chỉnh ví
          </button>
        </Section>
      )}

      <Section title="Subscription gần đây">
        <ul className="mt-3 divide-y divide-slate-100 text-sm">
          {(subsQuery.data?.items ?? []).map((sub) => (
            <li key={sub.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span className="min-w-0 break-words">
                <strong>{sub.plan.name}</strong> · {sub.user_email} · {sub.status}
                <span className="block text-slate-500">
                  Hết hạn {new Date(sub.ends_at).toLocaleDateString("vi-VN")} · Đã trả{" "}
                  {formatVnd(sub.price_paid_vnd)}
                </span>
              </span>
              {canManage && sub.status === "active" && (
                <span className="flex gap-2">
                  <button
                    onClick={() => {
                      if (window.confirm("Hủy subscription ngay và hoàn tiền vào ví người dùng?")) {
                        cancelMutation.mutate({ id: sub.id, refund: true });
                      }
                    }}
                    className="min-h-11 rounded-lg border border-red-300 px-3 py-2 font-medium text-red-700"
                  >
                    Hủy + hoàn tiền
                  </button>
                  <button
                    onClick={() => {
                      if (window.confirm("Hủy subscription ngay, không hoàn tiền?")) {
                        cancelMutation.mutate({ id: sub.id, refund: false });
                      }
                    }}
                    className="min-h-11 rounded-lg border border-slate-300 px-3 py-2 font-medium"
                  >
                    Hủy
                  </button>
                </span>
              )}
            </li>
          ))}
          {subsQuery.data?.items?.length === 0 && (
            <li className="py-3 text-slate-500">Chưa có subscription nào.</li>
          )}
        </ul>
        {cancelMutation.isError && (
          <p className="mt-2 text-sm text-red-600">{billingErrorMessage(cancelMutation.error)}</p>
        )}
      </Section>

      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Đơn nạp tiền gần đây">
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {(ordersQuery.data?.items ?? []).map((order) => (
              <li key={order.id} className="flex flex-wrap justify-between gap-2 py-3">
                <span className="min-w-0 break-words">
                  <strong>#{order.id}</strong> · {order.user_email}
                  <span className="block text-slate-500">
                    {order.provider} · {order.status}
                  </span>
                </span>
                <span className="font-medium">{formatVnd(order.amount_vnd)}</span>
              </li>
            ))}
            {ordersQuery.data?.items?.length === 0 && (
              <li className="py-3 text-slate-500">Chưa có đơn nạp nào.</li>
            )}
          </ul>
        </Section>

        <Section title="Ví người dùng">
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {(walletsQuery.data?.items ?? []).map((wallet) => (
              <li key={wallet.id} className="flex flex-wrap justify-between gap-2 py-3">
                <span className="min-w-0 break-words">
                  {wallet.user_email}
                  <span className="block text-slate-500">
                    #{wallet.user_id} · {wallet.user_role}
                  </span>
                </span>
                <span className="font-medium">{formatVnd(wallet.balance_vnd)}</span>
              </li>
            ))}
            {walletsQuery.data?.items?.length === 0 && (
              <li className="py-3 text-slate-500">Chưa có ví nào.</li>
            )}
          </ul>
        </Section>
      </div>

      <Section title="Giao dịch ví gần đây">
        <ul className="mt-3 divide-y divide-slate-100 text-sm">
          {(txQuery.data?.items ?? []).map((tx) => (
            <li key={tx.id} className="flex flex-wrap justify-between gap-2 py-3">
              <span className="min-w-0 break-words">
                <strong>{tx.type}</strong> · {tx.user_email}
                <span className="block text-slate-500">{tx.description}</span>
              </span>
              <span className={`font-semibold ${tx.amount_vnd >= 0 ? "text-emerald-700" : "text-red-600"}`}>
                {tx.amount_vnd >= 0 ? "+" : "−"}{formatVnd(Math.abs(tx.amount_vnd))}
              </span>
            </li>
          ))}
          {txQuery.data?.items?.length === 0 && (
            <li className="py-3 text-slate-500">Chưa có giao dịch nào.</li>
          )}
        </ul>
      </Section>

      <Section title="Gói Premium">
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {(plansQuery.data ?? []).map((plan) => {
            const edit = planEdits[plan.id] ?? {};
            return (
              <article key={plan.id} className="rounded-2xl border border-slate-200 p-4">
                <h3 className="font-bold">{plan.name}</h3>
                <p className="text-sm text-slate-500">
                  {plan.audience} · {plan.duration_days} ngày ·{" "}
                  {plan.is_active ? "đang bán" : "đã ẩn"}
                </p>
                <label className="mt-3 block text-sm font-medium">
                  Giá (VND)
                  <input
                    type="number" min="0" step="1000" disabled={!canPlans}
                    className={`${inputClass} mt-1`}
                    value={edit.price_vnd ?? plan.price_vnd}
                    onChange={(e) =>
                      setPlanEdits({ ...planEdits, [plan.id]: { ...edit, price_vnd: e.target.value } })
                    }
                  />
                </label>
                {plan.audience === "company" && (
                  <>
                    <label className="mt-3 block text-sm font-medium">
                      Quota tin đăng
                      <input
                        type="number" min="0" disabled={!canPlans}
                        className={`${inputClass} mt-1`}
                        value={edit.job_quota ?? plan.job_quota ?? ""}
                        onChange={(e) =>
                          setPlanEdits({ ...planEdits, [plan.id]: { ...edit, job_quota: e.target.value } })
                        }
                      />
                    </label>
                    <label className="mt-3 block text-sm font-medium">
                      Lượt ghim Nổi bật
                      <input
                        type="number" min="0" disabled={!canPlans}
                        className={`${inputClass} mt-1`}
                        value={edit.featured_credits ?? plan.featured_credits}
                        onChange={(e) =>
                          setPlanEdits({ ...planEdits, [plan.id]: { ...edit, featured_credits: e.target.value } })
                        }
                      />
                    </label>
                  </>
                )}
                {canPlans && (
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      onClick={() =>
                        planMutation.mutate({
                          id: plan.id,
                          payload: {
                            price_vnd: Number(edit.price_vnd ?? plan.price_vnd),
                            ...(plan.audience === "company"
                              ? {
                                  job_quota: Number(edit.job_quota ?? plan.job_quota),
                                  featured_credits: Number(edit.featured_credits ?? plan.featured_credits),
                                }
                              : {}),
                          },
                        })
                      }
                      className="min-h-11 rounded-lg bg-indigo-600 px-3 py-2 font-medium text-white"
                    >
                      Lưu thay đổi
                    </button>
                    <button
                      onClick={() =>
                        planMutation.mutate({
                          id: plan.id,
                          payload: { is_active: !plan.is_active },
                        })
                      }
                      className="min-h-11 rounded-lg border border-slate-300 px-3 py-2 font-medium"
                    >
                      {plan.is_active ? "Ẩn gói" : "Hiện gói"}
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
        {planMutation.isError && (
          <p className="mt-3 text-sm text-red-600">{billingErrorMessage(planMutation.error)}</p>
        )}
      </Section>
    </section>
  );
}

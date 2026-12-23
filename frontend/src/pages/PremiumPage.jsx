import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  billingErrorMessage,
  cancelAutoRenew,
  fetchPremiumMe,
  fetchPremiumPlans,
  fetchSubscriptions,
  formatVnd,
  purchasePlan,
} from "../api/billing";
import { useAuth } from "../features/auth/AuthContext";

const FREE_FEATURES = {
  candidate: [
    "Tìm kiếm việc làm cơ bản",
    "Nộp hồ sơ, lưu việc, chat với công ty",
  ],
  company: [
    "Đăng tối đa 5 tin đang hiển thị cùng lúc",
    "Xem hồ sơ ứng tuyển và chat với ứng viên",
  ],
};

export default function PremiumPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const audience = user?.role === "company" ? "company" : "candidate";

  const meQuery = useQuery({ queryKey: ["premium-me"], queryFn: fetchPremiumMe });
  const plansQuery = useQuery({
    queryKey: ["premium-plans", audience],
    queryFn: () => fetchPremiumPlans(audience),
  });
  const historyQuery = useQuery({
    queryKey: ["subscriptions"],
    queryFn: () => fetchSubscriptions({ page_size: 10 }),
  });

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ["premium-me"] });
    queryClient.invalidateQueries({ queryKey: ["subscriptions"] });
    queryClient.invalidateQueries({ queryKey: ["wallet"] });
    queryClient.invalidateQueries({ queryKey: ["wallet-transactions"] });
  }

  const purchaseMutation = useMutation({
    mutationFn: (plan) => purchasePlan(plan.slug),
    onSuccess: invalidate,
  });
  const cancelMutation = useMutation({
    mutationFn: cancelAutoRenew,
    onSuccess: invalidate,
  });

  const me = meQuery.data;

  function confirmPurchase(plan) {
    const ok = window.confirm(
      `Trừ ${formatVnd(plan.price_vnd)} từ ví để mua/gia hạn gói ${plan.name} (${plan.duration_days} ngày)?\n\nĐây là thanh toán giả lập (mock), không thu tiền thật.`,
    );
    if (ok) purchaseMutation.mutate(plan);
  }

  return (
    <section>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">Premium</h1>
          <p className="mt-2 max-w-2xl text-slate-600">
            {audience === "candidate"
              ? "Mở tìm kiếm nâng cao, điểm phù hợp, lưu bộ lọc nhận thông báo và gợi ý job theo hồ sơ."
              : "Tăng số lượng tin đăng cùng lúc và ghim tin Nổi bật để tiếp cận nhiều ứng viên hơn."}
          </p>
        </div>
        <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
          Thanh toán giả lập — chưa thu tiền thật
        </span>
      </div>

      <div className="mt-6 grid gap-4 rounded-3xl bg-white p-5 shadow-sm sm:grid-cols-3">
        <div>
          <p className="text-sm text-slate-500">Số dư ví</p>
          <p className="mt-1 text-2xl font-bold">
            {me ? formatVnd(me.wallet_balance_vnd) : "…"}
          </p>
          <Link to="/wallet" className="mt-1 inline-block text-sm font-medium text-indigo-600 hover:underline">
            Nạp tiền vào ví →
          </Link>
        </div>
        <div>
          <p className="text-sm text-slate-500">Gói hiện tại</p>
          <p className="mt-1 text-lg font-semibold">
            {me?.is_premium ? me.plan_name : "Free"}
          </p>
          {me?.expires_at && (
            <p className="text-sm text-slate-500">
              Hết hạn {new Date(me.expires_at).toLocaleDateString("vi-VN")}
              {me.auto_renew ? " · tự gia hạn bật" : ""}
            </p>
          )}
          {me?.is_premium && me.auto_renew && (
            <button
              onClick={() => cancelMutation.mutate()}
              disabled={cancelMutation.isPending}
              className="mt-2 min-h-11 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium disabled:opacity-50"
            >
              Hủy tự gia hạn
            </button>
          )}
        </div>
        {audience === "company" && me && (
          <div>
            <p className="text-sm text-slate-500">Quota tin đang đăng</p>
            <p className="mt-1 text-lg font-semibold">
              {me.job_quota_used}/{me.job_quota_limit} tin
            </p>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full bg-indigo-600"
                style={{
                  width: `${Math.min(100, (me.job_quota_used / Math.max(1, me.job_quota_limit)) * 100)}%`,
                }}
              />
            </div>
            <p className="mt-1 text-sm text-slate-500">
              Còn {me.featured_credits_remaining} lượt ghim Nổi bật
            </p>
          </div>
        )}
      </div>

      {purchaseMutation.isError && (
        <div className="mt-4 rounded-2xl bg-red-50 p-4 text-sm text-red-700">
          {billingErrorMessage(purchaseMutation.error)}{" "}
          <Link to="/wallet" className="font-semibold underline">
            Nạp tiền ngay
          </Link>
        </div>
      )}
      {purchaseMutation.isSuccess && (
        <div className="mt-4 rounded-2xl bg-emerald-50 p-4 text-sm text-emerald-700">
          Mua/gia hạn gói thành công. Quyền Premium đã được kích hoạt.
        </div>
      )}

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        <article className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold">Free</h2>
          <p className="mt-2 text-3xl font-bold">0đ</p>
          <ul className="mt-4 space-y-2 text-sm text-slate-600">
            {FREE_FEATURES[audience].map((feature) => (
              <li key={feature}>✓ {feature}</li>
            ))}
          </ul>
          {!me?.is_premium && (
            <p className="mt-5 rounded-lg bg-slate-100 px-3 py-2 text-center text-sm font-medium">
              Gói hiện tại
            </p>
          )}
        </article>

        {(plansQuery.data ?? []).map((plan) => {
          const isCurrent = me?.plan_slug === plan.slug;
          const insufficient = me && me.wallet_balance_vnd < plan.price_vnd;
          return (
            <article
              key={plan.id}
              className="rounded-3xl border-2 border-indigo-200 bg-white p-5 shadow-sm"
            >
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-lg font-bold">{plan.name}</h2>
                <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-800">
                  PREMIUM
                </span>
              </div>
              <p className="mt-2 text-3xl font-bold">
                {formatVnd(plan.price_vnd)}
                <span className="text-sm font-medium text-slate-500">
                  /{plan.duration_days} ngày
                </span>
              </p>
              <ul className="mt-4 space-y-2 text-sm text-slate-600">
                {plan.features.map((feature) => (
                  <li key={feature}>✓ {feature}</li>
                ))}
              </ul>
              <button
                onClick={() => confirmPurchase(plan)}
                disabled={purchaseMutation.isPending}
                className="mt-5 min-h-11 w-full rounded-lg bg-indigo-600 px-4 py-3 font-medium text-white disabled:opacity-50"
              >
                {isCurrent ? "Gia hạn thêm 30 ngày" : "Mua bằng số dư ví"}
              </button>
              {insufficient && (
                <p className="mt-2 text-center text-xs text-red-600">
                  Số dư chưa đủ —{" "}
                  <Link to="/wallet" className="font-semibold underline">
                    nạp tiền
                  </Link>
                </p>
              )}
            </article>
          );
        })}
      </div>

      {(historyQuery.data?.items?.length ?? 0) > 0 && (
        <div className="mt-8 rounded-3xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold">Lịch sử gói đã mua</h2>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {historyQuery.data.items.map((sub) => (
              <li key={sub.id} className="flex flex-wrap justify-between gap-2 py-3">
                <span>
                  <strong>{sub.plan.name}</strong> · {sub.status}
                  <span className="block text-slate-500">
                    {new Date(sub.starts_at).toLocaleDateString("vi-VN")} →{" "}
                    {new Date(sub.ends_at).toLocaleDateString("vi-VN")}
                  </span>
                </span>
                <span className="font-medium">{formatVnd(sub.price_paid_vnd)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

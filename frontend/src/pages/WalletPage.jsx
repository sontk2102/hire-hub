import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  billingErrorMessage,
  createTopupOrder,
  fetchTopupOrders,
  fetchWallet,
  fetchWalletTransactions,
  formatVnd,
  mockConfirmOrder,
} from "../api/billing";

const DENOMINATIONS = [50_000, 100_000, 200_000, 500_000, 1_000_000];

const ORDER_STATUS = {
  pending: "Chờ thanh toán",
  paid: "Đã thanh toán",
  failed: "Thất bại",
  cancelled: "Đã hủy",
  expired: "Hết hạn",
};

const TX_TYPE = {
  topup: "Nạp tiền",
  purchase: "Mua gói",
  refund: "Hoàn tiền",
  adjustment: "Điều chỉnh",
};

export default function WalletPage() {
  const queryClient = useQueryClient();
  const [amount, setAmount] = useState(100_000);
  const [customAmount, setCustomAmount] = useState("");
  const [pendingOrder, setPendingOrder] = useState(null);

  const walletQuery = useQuery({ queryKey: ["wallet"], queryFn: fetchWallet });
  const ordersQuery = useQuery({
    queryKey: ["topup-orders"],
    queryFn: () => fetchTopupOrders({ page_size: 10 }),
  });
  const txQuery = useQuery({
    queryKey: ["wallet-transactions"],
    queryFn: () => fetchWalletTransactions({ page_size: 20 }),
  });

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ["wallet"] });
    queryClient.invalidateQueries({ queryKey: ["topup-orders"] });
    queryClient.invalidateQueries({ queryKey: ["wallet-transactions"] });
    queryClient.invalidateQueries({ queryKey: ["premium-me"] });
  }

  const createMutation = useMutation({
    mutationFn: () => createTopupOrder(customAmount ? Number(customAmount) : amount),
    onSuccess: (order) => {
      setPendingOrder(order);
      invalidate();
    },
  });
  const confirmMutation = useMutation({
    mutationFn: (outcome) => mockConfirmOrder(pendingOrder.id, outcome),
    onSuccess: () => {
      setPendingOrder(null);
      invalidate();
    },
  });

  return (
    <section>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">Ví HireHub</h1>
          <p className="mt-2 text-slate-600">
            Nạp tiền vào ví để mua gói Premium.{" "}
            <Link to="/premium" className="font-medium text-indigo-600 hover:underline">
              Xem các gói Premium →
            </Link>
          </p>
        </div>
        <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
          Cổng thanh toán giả lập (mock) — không thu tiền thật, không nhập thẻ
        </span>
      </div>

      <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
        <p className="text-sm text-slate-500">Số dư hiện tại</p>
        <p className="mt-1 text-3xl font-bold">
          {walletQuery.data ? formatVnd(walletQuery.data.balance_vnd) : "…"}
        </p>
      </div>

      <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
        <h2 className="text-lg font-bold">Nạp tiền</h2>
        <div className="mt-4 flex flex-wrap gap-2">
          {DENOMINATIONS.map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => {
                setAmount(value);
                setCustomAmount("");
              }}
              className={`min-h-11 rounded-lg px-4 py-2.5 font-medium ${
                !customAmount && amount === value
                  ? "bg-indigo-600 text-white"
                  : "border border-slate-300 bg-white"
              }`}
            >
              {formatVnd(value)}
            </button>
          ))}
        </div>
        <label className="mt-4 block text-sm font-medium">
          Hoặc nhập số tiền khác (10.000đ – 10.000.000đ)
          <input
            type="number"
            min="10000"
            max="10000000"
            step="1000"
            value={customAmount}
            onChange={(e) => setCustomAmount(e.target.value)}
            placeholder="Ví dụ: 150000"
            className="mt-1 min-h-11 w-full max-w-sm rounded-lg border border-slate-300 px-3 py-2.5"
          />
        </label>
        {createMutation.isError && (
          <p className="mt-3 text-sm text-red-600">
            {billingErrorMessage(createMutation.error)}
          </p>
        )}
        <button
          onClick={() => createMutation.mutate()}
          disabled={createMutation.isPending}
          className="mt-4 min-h-11 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white disabled:opacity-50"
        >
          Tạo đơn nạp tiền
        </button>
      </div>

      {pendingOrder && (
        <div className="mt-6 rounded-3xl border-2 border-amber-300 bg-amber-50 p-5">
          <h2 className="text-lg font-bold">Checkout giả lập (mock)</h2>
          <p className="mt-2 text-sm text-slate-700">
            Đơn <strong>#{pendingOrder.id}</strong> ·{" "}
            <strong>{formatVnd(pendingOrder.amount_vnd)}</strong> · hết hạn{" "}
            {new Date(pendingOrder.expires_at).toLocaleTimeString("vi-VN")}
          </p>
          <p className="mt-1 text-sm text-slate-600">
            Đây là bước mô phỏng cổng thanh toán để demo. Bấm “Thanh toán
            thành công” để cộng tiền vào ví; không có tiền thật nào bị trừ.
          </p>
          {confirmMutation.isError && (
            <p className="mt-3 text-sm text-red-600">
              {billingErrorMessage(confirmMutation.error)}
            </p>
          )}
          <div className="mt-4 flex flex-col gap-2 min-[420px]:flex-row min-[420px]:flex-wrap">
            <button
              onClick={() => confirmMutation.mutate("success")}
              disabled={confirmMutation.isPending}
              className="min-h-11 rounded-lg bg-emerald-600 px-4 py-3 font-medium text-white disabled:opacity-50"
            >
              Thanh toán thành công (mock)
            </button>
            <button
              onClick={() => confirmMutation.mutate("failed")}
              disabled={confirmMutation.isPending}
              className="min-h-11 rounded-lg border border-red-300 bg-white px-4 py-3 font-medium text-red-700 disabled:opacity-50"
            >
              Mô phỏng thất bại
            </button>
            <button
              onClick={() => confirmMutation.mutate("cancelled")}
              disabled={confirmMutation.isPending}
              className="min-h-11 rounded-lg border border-slate-300 bg-white px-4 py-3 font-medium disabled:opacity-50"
            >
              Hủy đơn
            </button>
          </div>
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="rounded-3xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold">Lịch sử giao dịch ví</h2>
          {txQuery.isLoading && <p className="mt-3 text-slate-500">Đang tải…</p>}
          {txQuery.data?.items?.length === 0 && (
            <p className="mt-3 text-sm text-slate-500">Chưa có giao dịch nào.</p>
          )}
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {(txQuery.data?.items ?? []).map((tx) => (
              <li key={tx.id} className="flex flex-wrap justify-between gap-2 py-3">
                <span className="min-w-0">
                  <strong>{TX_TYPE[tx.type] ?? tx.type}</strong>
                  <span className="block break-words text-slate-500">
                    {tx.description}
                  </span>
                  <span className="block text-xs text-slate-400">
                    {new Date(tx.created_at).toLocaleString("vi-VN")} · Số dư sau:{" "}
                    {formatVnd(tx.balance_after)}
                  </span>
                </span>
                <span
                  className={`font-semibold ${tx.amount_vnd >= 0 ? "text-emerald-700" : "text-red-600"}`}
                >
                  {tx.amount_vnd >= 0 ? "+" : "−"}
                  {formatVnd(Math.abs(tx.amount_vnd))}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-3xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-bold">Đơn nạp tiền gần đây</h2>
          {ordersQuery.data?.items?.length === 0 && (
            <p className="mt-3 text-sm text-slate-500">Chưa có đơn nạp nào.</p>
          )}
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {(ordersQuery.data?.items ?? []).map((order) => (
              <li key={order.id} className="flex flex-wrap justify-between gap-2 py-3">
                <span>
                  <strong>Đơn #{order.id}</strong> · {order.provider}
                  <span className="block text-slate-500">
                    {ORDER_STATUS[order.status] ?? order.status} ·{" "}
                    {new Date(order.created_at).toLocaleString("vi-VN")}
                  </span>
                </span>
                <span className="font-medium">{formatVnd(order.amount_vnd)}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}

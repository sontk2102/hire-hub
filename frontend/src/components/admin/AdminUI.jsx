import { useState } from "react";

export function AdminPageHeader({ title, description }) {
  return (
    <div>
      <h1 className="break-words text-2xl font-bold sm:text-3xl">{title}</h1>
      {description && <p className="mt-2 text-slate-600">{description}</p>}
    </div>
  );
}

export function StatCard({ label, value, hint }) {
  return (
    <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-bold sm:text-3xl">{value}</p>
      {hint && <p className="mt-1 break-words text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function AdminLoading() {
  return (
    <div className="mt-6 space-y-3" aria-label="Đang tải">
      {[1, 2, 3].map((item) => (
        <div key={item} className="h-24 animate-pulse rounded-2xl bg-slate-200" />
      ))}
    </div>
  );
}

export function AdminError({ message, onRetry }) {
  return (
    <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
      <p className="text-red-600">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-4 min-h-11 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
      >
        Thử lại
      </button>
    </div>
  );
}

export function AdminPagination({ page, totalPages, onPageChange }) {
  if (totalPages <= 1) return null;
  return (
    <div className="mt-6 flex flex-wrap items-center justify-center gap-2 sm:gap-3">
      <button
        type="button"
        disabled={page <= 1}
        onClick={() => onPageChange(page - 1)}
        className="min-h-11 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium disabled:opacity-50 min-[420px]:flex-none sm:px-4"
      >
        ← Trang trước
      </button>
      <span className="order-first w-full text-center text-sm text-slate-600 min-[420px]:order-none min-[420px]:w-auto">
        {page} / {totalPages}
      </span>
      <button
        type="button"
        disabled={page >= totalPages}
        onClick={() => onPageChange(page + 1)}
        className="min-h-11 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium disabled:opacity-50 min-[420px]:flex-none sm:px-4"
      >
        Trang sau →
      </button>
    </div>
  );
}

/** Confirmation dialog with an optional reason, used for sensitive
 * admin actions (lock user, close job). The reason lands in the
 * audit log. */
export function ConfirmActionDialog({
  title,
  description,
  confirmLabel,
  danger = false,
  requireReason = false,
  pending = false,
  onCancel,
  onConfirm,
}) {
  const [reason, setReason] = useState("");
  const reasonMissing = requireReason && reason.trim().length < 3;
  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 p-4 sm:items-center"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="w-full max-w-md rounded-3xl bg-white p-5 shadow-xl sm:p-6">
        <h2 className="break-words text-lg font-bold">{title}</h2>
        {description && (
          <p className="mt-2 break-words text-sm text-slate-600">
            {description}
          </p>
        )}
        <label className="mt-4 block text-sm font-medium">
          Lý do {requireReason ? "(bắt buộc)" : "(tùy chọn, ghi vào nhật ký)"}
          <textarea
            value={reason}
            rows={3}
            maxLength={1000}
            onChange={(event) => setReason(event.target.value)}
            className="mt-1 w-full resize-none rounded-lg border border-slate-300 px-3 py-2.5"
            placeholder="Ví dụ: spam, vi phạm quy định…"
          />
        </label>
        <div className="mt-5 flex flex-col gap-2 min-[420px]:flex-row min-[420px]:justify-end">
          <button
            type="button"
            onClick={onCancel}
            disabled={pending}
            className="min-h-11 rounded-lg border border-slate-300 px-4 py-2.5 font-medium disabled:opacity-60"
          >
            Hủy
          </button>
          <button
            type="button"
            disabled={pending || reasonMissing}
            onClick={() => onConfirm(reason.trim())}
            className={`min-h-11 rounded-lg px-4 py-2.5 font-medium text-white disabled:opacity-60 ${
              danger ? "bg-red-600" : "bg-indigo-600"
            }`}
          >
            {pending ? "Đang xử lý…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function formatAdminDate(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(new Date(value));
}


export function AdminForbidden({ permission }) {
  return (
    <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
      <h2 className="text-lg font-bold">Chưa được cấp quyền</h2>
      <p className="mt-2 break-words text-sm text-slate-600">
        Tài khoản admin của bạn chưa có quyền
        {permission ? (
          <>
            {" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">
              {permission}
            </code>
          </>
        ) : null}{" "}
        để xem mục này. Hãy liên hệ super admin để được gán role phù hợp.
      </p>
    </div>
  );
}

export function SuperAdminBadge() {
  return (
    <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
      Super Admin · bypass mọi quyền
    </span>
  );
}

export const APPLICATION_STATUS_LABELS = {
  pending: "Chờ xử lý",
  reviewing: "Đang xem xét",
  interview: "Phỏng vấn",
  offer: "Nhận offer",
  rejected: "Từ chối",
};

// Mirrors the backend state machine (application_service.py):
// offer/rejected are terminal, no skipping stages or going backwards.
export const ALLOWED_NEXT_STATUSES = {
  pending: ["reviewing", "rejected"],
  reviewing: ["interview", "rejected"],
  interview: ["offer", "rejected"],
  offer: [],
  rejected: [],
};

export function allowedStatusOptions(currentStatus) {
  return [currentStatus, ...(ALLOWED_NEXT_STATUSES[currentStatus] ?? [])];
}

const STATUS_STYLES = {
  pending: "bg-amber-50 text-amber-700",
  reviewing: "bg-sky-50 text-sky-700",
  interview: "bg-violet-50 text-violet-700",
  offer: "bg-emerald-50 text-emerald-700",
  rejected: "bg-red-50 text-red-700",
};

export default function ApplicationStatusBadge({ status }) {
  return (
    <span
      className={`shrink-0 whitespace-nowrap rounded-full px-3 py-1 text-xs font-medium ${STATUS_STYLES[status] ?? "bg-slate-100 text-slate-600"}`}
    >
      {APPLICATION_STATUS_LABELS[status] ?? status}
    </span>
  );
}

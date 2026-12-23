import { formatAbsoluteTime, formatRelativeTime } from "../utils/time";

// One notification row, shared by the header dropdown (compact) and
// the /notifications page (with a delete button). The whole row is a
// button: clicking marks it read and follows its internal link.
export default function NotificationItem({
  notification,
  onOpen,
  onDelete,
  deleting = false,
  compact = false,
}) {
  const unread = !notification.read_at;
  return (
    <div
      className={`flex items-start gap-1 ${
        unread ? "bg-indigo-50/70" : "bg-white"
      } ${compact ? "" : "rounded-2xl shadow-sm"}`}
    >
      <button
        type="button"
        onClick={() => onOpen(notification)}
        className={`flex min-w-0 flex-1 items-start gap-2.5 text-left ${
          compact ? "px-4 py-3" : "px-4 py-4 sm:px-5"
        } hover:bg-indigo-50 focus-visible:outline-2 focus-visible:outline-indigo-600 ${
          compact ? "" : "rounded-2xl"
        }`}
        aria-label={`${notification.title}${unread ? " (chưa đọc)" : ""}`}
      >
        <span
          aria-hidden="true"
          className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
            unread ? "bg-indigo-600" : "bg-transparent"
          }`}
        />
        <span className="min-w-0 flex-1">
          <span
            className={`block break-words text-sm ${
              unread ? "font-semibold text-slate-900" : "font-medium text-slate-700"
            }`}
          >
            {notification.title}
          </span>
          {notification.body && (
            <span className="mt-0.5 line-clamp-2 block break-words text-sm text-slate-600">
              {notification.body}
            </span>
          )}
          <span
            className="mt-1 block text-xs text-slate-500"
            title={formatAbsoluteTime(notification.created_at)}
          >
            {formatRelativeTime(notification.created_at)}
          </span>
        </span>
      </button>
      {onDelete && (
        <button
          type="button"
          onClick={() => onDelete(notification)}
          disabled={deleting}
          aria-label={`Xóa thông báo: ${notification.title}`}
          title="Xóa thông báo"
          className="mr-2 mt-2 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-5 w-5"
          >
            <path d="M3 6h18" />
            <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2" />
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" />
            <path d="M10 11v6M14 11v6" />
          </svg>
        </button>
      )}
    </div>
  );
}

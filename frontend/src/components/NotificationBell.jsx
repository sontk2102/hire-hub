import { useEffect, useId, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useNotifications } from "../features/notifications/NotificationsContext";
import { safeInternalPath } from "../utils/time";
import NotificationItem from "./NotificationItem";

const DROPDOWN_LIMIT = 8;

// Header bell: unread badge + dropdown on desktop, full-width panel
// under the header on mobile. Distinct from the "Tin nhắn" chat
// badge, which keeps counting unread conversations.
export default function NotificationBell() {
  const {
    items,
    unreadCount,
    initialLoading,
    listError,
    refresh,
    markRead,
    markAllRead,
  } = useNotifications();
  const [open, setOpen] = useState(false);
  const [markingAll, setMarkingAll] = useState(false);
  const containerRef = useRef(null);
  const buttonRef = useRef(null);
  const navigate = useNavigate();
  const location = useLocation();
  const panelId = useId();

  // Close on navigation (including the "view all" link below).
  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(event) {
      if (!containerRef.current?.contains(event.target)) setOpen(false);
    }
    function onKeyDown(event) {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  function toggle() {
    if (!open) refresh();
    setOpen(!open);
  }

  function handleOpen(notification) {
    setOpen(false);
    // Fire and forget: navigation must not wait on the mark-read
    // request, and the optimistic update already cleared the badge.
    markRead(notification.id).catch(() => {});
    const path = safeInternalPath(notification.link);
    if (path) navigate(path);
  }

  async function handleMarkAll() {
    setMarkingAll(true);
    try {
      await markAllRead();
    } catch {
      // Context refreshes from the server on failure.
    } finally {
      setMarkingAll(false);
    }
  }

  const visibleItems = items.slice(0, DROPDOWN_LIMIT);

  return (
    <div ref={containerRef} className="relative shrink-0">
      <button
        ref={buttonRef}
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-controls={panelId}
        aria-haspopup="true"
        aria-label={
          unreadCount > 0
            ? `Thông báo, ${unreadCount} chưa đọc`
            : "Thông báo"
        }
        className="relative inline-flex h-11 w-11 items-center justify-center rounded-lg border border-slate-300 bg-white text-slate-700 hover:border-indigo-300 hover:text-indigo-600 md:border-transparent md:bg-transparent"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-6 w-6"
        >
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {unreadCount > 0 && (
          <span
            aria-hidden="true"
            className="absolute -right-1 -top-1 rounded-full bg-red-500 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white"
          >
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          id={panelId}
          role="region"
          aria-label="Danh sách thông báo"
          className="fixed inset-x-4 top-[4.75rem] z-50 flex max-h-[calc(100dvh-6rem)] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl sm:top-20 md:absolute md:inset-x-auto md:right-0 md:top-full md:mt-2 md:w-96 md:max-w-[calc(100vw-2rem)]"
        >
          <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
            <h2 className="text-base font-semibold">Thông báo</h2>
            <button
              type="button"
              onClick={handleMarkAll}
              disabled={unreadCount === 0 || markingAll}
              className="shrink-0 rounded-lg px-2 py-2 text-sm font-medium text-indigo-600 hover:bg-indigo-50 disabled:cursor-not-allowed disabled:text-slate-400 disabled:hover:bg-transparent"
            >
              Đánh dấu đã đọc tất cả
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto">
            {initialLoading && items.length === 0 && (
              <div className="space-y-2 px-4 py-4" aria-label="Đang tải thông báo">
                {[1, 2, 3].map((item) => (
                  <div
                    key={item}
                    className="h-14 animate-pulse rounded-xl bg-slate-100"
                  />
                ))}
              </div>
            )}

            {!initialLoading && listError && items.length === 0 && (
              <div className="px-4 py-8 text-center">
                <p className="text-sm text-red-600">
                  Không tải được thông báo.
                </p>
                <button
                  type="button"
                  onClick={() => refresh()}
                  className="mt-3 min-h-11 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white"
                >
                  Thử lại
                </button>
              </div>
            )}

            {!initialLoading && !listError && items.length === 0 && (
              <p className="px-4 py-8 text-center text-sm text-slate-500">
                Bạn chưa có thông báo nào.
              </p>
            )}

            {visibleItems.length > 0 && (
              <ul className="divide-y divide-slate-100">
                {visibleItems.map((notification) => (
                  <li key={notification.id}>
                    <NotificationItem
                      notification={notification}
                      onOpen={handleOpen}
                      compact
                    />
                  </li>
                ))}
              </ul>
            )}
          </div>

          <Link
            to="/notifications"
            onClick={() => setOpen(false)}
            className="block border-t border-slate-100 px-4 py-3 text-center text-sm font-medium text-indigo-600 hover:bg-indigo-50"
          >
            Xem tất cả thông báo
          </Link>
        </div>
      )}
    </div>
  );
}

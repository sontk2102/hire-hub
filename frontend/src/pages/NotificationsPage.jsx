import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import NotificationItem from "../components/NotificationItem";
import { useNotifications } from "../features/notifications/NotificationsContext";
import { safeInternalPath } from "../utils/time";

export default function NotificationsPage() {
  const {
    items,
    unreadCount,
    hasMore,
    initialLoading,
    loadingMore,
    listError,
    refresh,
    loadMore,
    markRead,
    markAllRead,
    remove,
  } = useNotifications();
  const navigate = useNavigate();
  const [markingAll, setMarkingAll] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [actionError, setActionError] = useState("");

  // The shared list may be stale (or only hold the dropdown's newest
  // page); merging a fresh first page keeps older loaded items.
  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleOpen(notification) {
    markRead(notification.id).catch(() => {
      setActionError("Không đánh dấu đã đọc được, hãy thử lại.");
    });
    const path = safeInternalPath(notification.link);
    if (path) navigate(path);
  }

  async function handleMarkAll() {
    setMarkingAll(true);
    setActionError("");
    try {
      await markAllRead();
    } catch {
      setActionError("Không đánh dấu đã đọc tất cả được, hãy thử lại.");
    } finally {
      setMarkingAll(false);
    }
  }

  async function handleDelete(notification) {
    setDeletingId(notification.id);
    setActionError("");
    try {
      await remove(notification.id);
    } catch {
      setActionError("Không xóa được thông báo, hãy thử lại.");
    } finally {
      setDeletingId(null);
    }
  }

  async function handleLoadMore() {
    setActionError("");
    try {
      await loadMore();
    } catch {
      setActionError("Không tải thêm được thông báo, hãy thử lại.");
    }
  }

  return (
    <section className="mx-auto w-full max-w-3xl">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="break-words text-2xl font-bold sm:text-3xl">
            Thông báo
          </h1>
          <p className="mt-2 text-slate-600">
            {unreadCount > 0
              ? `Bạn có ${unreadCount} thông báo chưa đọc.`
              : "Cập nhật về hồ sơ ứng tuyển, tin tuyển dụng và tin nhắn của bạn."}
          </p>
        </div>
        <button
          type="button"
          onClick={handleMarkAll}
          disabled={unreadCount === 0 || markingAll}
          className="min-h-11 shrink-0 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium hover:border-indigo-300 hover:text-indigo-600 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Đánh dấu đã đọc tất cả
        </button>
      </div>

      {actionError && (
        <p
          role="alert"
          className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {actionError}
        </p>
      )}

      <div className="mt-6">
        {initialLoading && items.length === 0 && (
          <div className="space-y-3" aria-label="Đang tải thông báo">
            {[1, 2, 3].map((item) => (
              <div
                key={item}
                className="h-24 animate-pulse rounded-2xl bg-slate-200"
              />
            ))}
          </div>
        )}

        {!initialLoading && listError && items.length === 0 && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="text-red-600">Không tải được thông báo.</p>
            <button
              type="button"
              onClick={() => refresh()}
              className="mt-4 min-h-11 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
            >
              Thử lại
            </button>
          </div>
        )}

        {!initialLoading && !listError && items.length === 0 && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="font-medium">Bạn chưa có thông báo nào.</p>
            <p className="mt-1 text-sm text-slate-500">
              Thông báo mới về hồ sơ ứng tuyển và tin tuyển dụng sẽ xuất
              hiện tại đây.
            </p>
          </div>
        )}

        {items.length > 0 && (
          <>
            <ul className="space-y-3">
              {items.map((notification) => (
                <li key={notification.id}>
                  <NotificationItem
                    notification={notification}
                    onOpen={handleOpen}
                    onDelete={handleDelete}
                    deleting={deletingId === notification.id}
                  />
                </li>
              ))}
            </ul>
            <div className="mt-6 text-center">
              {hasMore ? (
                <button
                  type="button"
                  onClick={handleLoadMore}
                  disabled={loadingMore}
                  className="min-h-11 w-full rounded-lg border border-slate-300 bg-white px-5 py-3 font-medium hover:border-indigo-300 hover:text-indigo-600 disabled:opacity-50 min-[420px]:w-auto"
                >
                  {loadingMore ? "Đang tải..." : "Tải thêm thông báo"}
                </button>
              ) : (
                <p className="text-sm text-slate-500">
                  Bạn đã xem hết thông báo.
                </p>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
}

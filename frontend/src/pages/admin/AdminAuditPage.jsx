import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { fetchAdminAuditLogs } from "../../api/admin";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
  AdminPagination,
  formatAdminDate,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

const PAGE_SIZE = 20;

export default function AdminAuditPage() {
  const { hasPermission } = useAuth();
  const canView = hasPermission("audit.view");
  const [action, setAction] = useState("");
  const [targetType, setTargetType] = useState("");
  const [page, setPage] = useState(1);

  const logsQuery = useQuery({
    enabled: canView,
    queryKey: ["admin-audit-logs", action, targetType, page],
    queryFn: () =>
      fetchAdminAuditLogs({
        action,
        target_type: targetType,
        page,
        page_size: PAGE_SIZE,
      }),
  });
  const totalPages = logsQuery.data
    ? Math.max(1, Math.ceil(logsQuery.data.total / PAGE_SIZE))
    : page;
  useEffect(() => {
    // Only clamp once fresh data for this page has arrived; while
    // fetching, data is undefined and totalPages falls back to page.
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  return (
    <section>
      <AdminPageHeader
        title="Nhật ký quản trị"
        description="Mọi hành động nhạy cảm của admin đều được ghi lại: khóa/mở tài khoản, đóng/mở tin và xem nội dung chat để kiểm duyệt."
      />
      {!canView && <AdminForbidden permission="audit.view" />}

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-medium">
          Hành động
          <select
            value={action}
            onChange={(event) => {
              setAction(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          >
            <option value="">Tất cả</option>
            <option value="user.lock">Khóa tài khoản</option>
            <option value="user.unlock">Mở khóa tài khoản</option>
            <option value="job.close">Đóng tin</option>
            <option value="job.reopen">Mở lại tin</option>
            <option value="conversation.view_messages">
              Xem nội dung chat (kiểm duyệt)
            </option>
          </select>
        </label>
        <label className="text-sm font-medium">
          Đối tượng
          <select
            value={targetType}
            onChange={(event) => {
              setTargetType(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          >
            <option value="">Tất cả</option>
            <option value="user">Người dùng</option>
            <option value="job">Tin tuyển dụng</option>
            <option value="conversation">Cuộc trò chuyện</option>
          </select>
        </label>
      </div>

      {logsQuery.isLoading && <AdminLoading />}
      {logsQuery.isError && (
        <AdminError
          message="Không tải được nhật ký quản trị."
          onRetry={() => logsQuery.refetch()}
        />
      )}
      {logsQuery.isSuccess && logsQuery.data.total === 0 && (
        <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
          Chưa có hành động quản trị nào khớp bộ lọc.
        </div>
      )}
      {logsQuery.isSuccess && logsQuery.data.total > 0 && (
        <>
          <div className="mt-6 space-y-3">
            {logsQuery.data.items.map((log) => (
              <article
                key={log.id}
                className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
              >
                <p className="break-words font-semibold">{log.action}</p>
                <p className="mt-1 break-all text-sm text-slate-600">
                  {log.target_type} #{log.target_id} · bởi {log.admin_email}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {formatAdminDate(log.created_at)}
                </p>
                {log.reason && (
                  <p className="mt-2 whitespace-pre-line break-words rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
                    Lý do: {log.reason}
                  </p>
                )}
                {log.details && (
                  <p className="mt-2 break-all text-xs text-slate-500">
                    {Object.entries(log.details)
                      .map(([key, value]) => `${key}: ${value}`)
                      .join(" · ")}
                  </p>
                )}
              </article>
            ))}
          </div>
          <AdminPagination
            page={page}
            totalPages={totalPages}
            onPageChange={setPage}
          />
        </>
      )}
    </section>
  );
}

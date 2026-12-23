import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { fetchAdminJobs, setAdminJobStatus } from "../../api/admin";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
  AdminPagination,
  ConfirmActionDialog,
  formatAdminDate,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

const PAGE_SIZE = 20;
const STATUS_LABELS = {
  draft: "Nháp",
  published: "Đang đăng",
  closed: "Đã đóng",
};
const STATUS_STYLES = {
  draft: "bg-slate-100 text-slate-600",
  published: "bg-emerald-50 text-emerald-700",
  closed: "bg-red-50 text-red-700",
};

export default function AdminJobsPage() {
  const { hasPermission } = useAuth();
  const canView = hasPermission("jobs.view");
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [confirmTarget, setConfirmTarget] = useState(null);

  const jobsQuery = useQuery({
    enabled: canView,
    queryKey: ["admin-jobs", search, status, page],
    queryFn: () =>
      fetchAdminJobs({ search, status, page, page_size: PAGE_SIZE }),
  });

  const statusMutation = useMutation({
    mutationFn: ({ jobId, nextStatus, reason }) =>
      setAdminJobStatus(jobId, nextStatus, reason),
    onSuccess: (_data, variables) => {
      setConfirmTarget(null);
      setErrorMessage("");
      setNotice(
        variables.nextStatus === "closed"
          ? "Đã đóng tin tuyển dụng."
          : "Đã mở lại tin tuyển dụng.",
      );
      queryClient.invalidateQueries({ queryKey: ["admin-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["admin-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: () => {
      setConfirmTarget(null);
      setErrorMessage("Không cập nhật được tin tuyển dụng, hãy thử lại.");
    },
  });

  const totalPages = jobsQuery.data
    ? Math.max(1, Math.ceil(jobsQuery.data.total / PAGE_SIZE))
    : page;
  useEffect(() => {
    // Only clamp once fresh data for this page has arrived; while
    // fetching, data is undefined and totalPages falls back to page.
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  return (
    <section>
      <AdminPageHeader
        title="Quản lý tin tuyển dụng"
        description="Tìm kiếm theo tiêu đề/địa điểm/công ty, đóng tin vi phạm hoặc mở lại tin đã đóng."
      />
      {!canView && <AdminForbidden permission="jobs.view" />}
      {notice && (
        <p className="mt-5 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {notice}
        </p>
      )}
      {errorMessage && (
        <p className="mt-5 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          {errorMessage}
        </p>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-medium">
          Tìm kiếm
          <input
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            placeholder="Tiêu đề, địa điểm hoặc công ty"
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          />
        </label>
        <label className="text-sm font-medium">
          Trạng thái
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          >
            <option value="">Tất cả</option>
            <option value="published">Đang đăng</option>
            <option value="draft">Nháp</option>
            <option value="closed">Đã đóng</option>
          </select>
        </label>
      </div>

      {jobsQuery.isLoading && <AdminLoading />}
      {jobsQuery.isError && (
        <AdminError
          message="Không tải được danh sách tin tuyển dụng."
          onRetry={() => jobsQuery.refetch()}
        />
      )}
      {jobsQuery.isSuccess && jobsQuery.data.total === 0 && (
        <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
          Không có tin nào khớp bộ lọc.
        </div>
      )}
      {jobsQuery.isSuccess && jobsQuery.data.total > 0 && (
        <>
          <div className="mt-6 space-y-3">
            {jobsQuery.data.items.map((job) => (
              <article
                key={job.id}
                className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="break-words font-semibold">{job.title}</p>
                    <p className="mt-1 break-words text-sm text-slate-600">
                      {job.company_name} · {job.location}
                    </p>
                    <p className="mt-1 break-all text-xs text-slate-500">
                      Chủ tin: {job.owner_email} · {job.applications_count}{" "}
                      hồ sơ · Cập nhật {formatAdminDate(job.updated_at)}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${STATUS_STYLES[job.status]}`}
                  >
                    {STATUS_LABELS[job.status] ?? job.status}
                  </span>
                </div>
                <div className="mt-3">
                  {job.status === "closed" ? (
                    <button
                      type="button"
                      disabled={!hasPermission("jobs.reopen")}
                      onClick={() =>
                        setConfirmTarget({ job, nextStatus: "published" })
                      }
                      className="min-h-11 w-full rounded-lg bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-700 disabled:opacity-50 sm:w-auto"
                    >
                      Mở lại tin
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={!hasPermission("jobs.close")}
                      onClick={() =>
                        setConfirmTarget({ job, nextStatus: "closed" })
                      }
                      className="min-h-11 w-full rounded-lg bg-red-50 px-4 py-2.5 text-sm font-medium text-red-700 disabled:opacity-50 sm:w-auto"
                    >
                      Đóng tin
                    </button>
                  )}
                </div>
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

      {confirmTarget && (
        <ConfirmActionDialog
          title={
            confirmTarget.nextStatus === "closed"
              ? `Đóng tin “${confirmTarget.job.title}”?`
              : `Mở lại tin “${confirmTarget.job.title}”?`
          }
          description={
            confirmTarget.nextStatus === "closed"
              ? "Tin sẽ biến mất khỏi danh sách công khai và ứng viên không nộp hồ sơ mới được nữa. Hồ sơ đã nộp vẫn được giữ."
              : "Tin sẽ hiển thị công khai trở lại."
          }
          confirmLabel={
            confirmTarget.nextStatus === "closed" ? "Đóng tin" : "Mở lại tin"
          }
          danger={confirmTarget.nextStatus === "closed"}
          pending={statusMutation.isPending}
          onCancel={() => setConfirmTarget(null)}
          onConfirm={(reason) =>
            statusMutation.mutate({
              jobId: confirmTarget.job.id,
              nextStatus: confirmTarget.nextStatus,
              reason,
            })
          }
        />
      )}
    </section>
  );
}

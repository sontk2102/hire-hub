import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { deleteJob, fetchCompanyJobs, updateJob } from "../api/jobs";
import {
  EXPERIENCE_LABELS,
  JOB_STATUS_LABELS,
  JOB_TYPE_LABELS,
  formatDate,
  formatSalary,
} from "../components/JobCard";

const PAGE_SIZE = 10;

const STATUS_STYLES = {
  draft: "bg-amber-50 text-amber-700",
  published: "bg-emerald-50 text-emerald-700",
  closed: "bg-slate-100 text-slate-600",
};

export default function CompanyJobsPage() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState(location.state?.message ?? "");
  const [errorMessage, setErrorMessage] = useState("");

  const jobsQuery = useQuery({
    queryKey: ["company-jobs", status, page],
    queryFn: () =>
      fetchCompanyJobs({ status, page, page_size: PAGE_SIZE }),
  });

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ["company-jobs"] });
    queryClient.invalidateQueries({ queryKey: ["jobs"] });
    queryClient.invalidateQueries({ queryKey: ["latest-jobs"] });
    queryClient.invalidateQueries({ queryKey: ["company-dashboard"] });
  }

  const statusMutation = useMutation({
    mutationFn: ({ id, nextStatus }) => updateJob(id, { status: nextStatus }),
    onSuccess: (_data, variables) => {
      setErrorMessage("");
      setNotice(
        variables.nextStatus === "published"
          ? "Đã đăng tin tuyển dụng."
          : "Đã đóng tin tuyển dụng.",
      );
      invalidate();
    },
    onError: () => setErrorMessage("Không cập nhật được trạng thái, hãy thử lại."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id) => deleteJob(id),
    onSuccess: () => {
      setErrorMessage("");
      setNotice("Đã xóa tin tuyển dụng.");
      invalidate();
    },
    onError: () => setErrorMessage("Không xóa được tin, hãy thử lại."),
  });

  function handleDelete(job) {
    if (window.confirm(`Xóa tin "${job.title}"? Hành động này không thể hoàn tác.`)) {
      deleteMutation.mutate(job.id);
    }
  }

  const totalPages = jobsQuery.data
    ? Math.max(1, Math.ceil(jobsQuery.data.total / PAGE_SIZE))
    : 1;

  // Clamp back to the last real page (hand-edited URL, or the last
  // item of a page was just deleted/withdrawn/unsaved).
  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  return (
    <section>
      <div className="flex flex-col items-stretch justify-between gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div>
          <h1 className="break-words text-2xl font-bold sm:text-3xl">Tin tuyển dụng của tôi</h1>
          <p className="mt-2 text-slate-600">
            Quản lý tin nháp, tin đang tuyển và tin đã đóng.
          </p>
        </div>
        <Link
          to="/company/jobs/new"
          className="rounded-lg bg-indigo-600 px-5 py-3 text-center font-medium text-white"
        >
          + Đăng tin mới
        </Link>
      </div>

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

      <label className="mt-6 block w-full max-w-xs text-sm font-medium">
        Trạng thái
        <select
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
        >
          <option value="">Tất cả</option>
          {Object.entries(JOB_STATUS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>

      <div className="mt-6">
        {jobsQuery.isLoading && (
          <div className="space-y-3" aria-label="Đang tải">
            {[1, 2, 3].map((item) => (
              <div
                key={item}
                className="h-28 animate-pulse rounded-2xl bg-slate-200"
              />
            ))}
          </div>
        )}

        {jobsQuery.isError && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="text-red-600">Không tải được danh sách tin.</p>
            <button
              onClick={() => jobsQuery.refetch()}
              className="mt-4 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
            >
              Thử lại
            </button>
          </div>
        )}

        {jobsQuery.isSuccess && jobsQuery.data.total === 0 && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="font-medium">
              {status
                ? "Không có tin nào ở trạng thái này."
                : "Bạn chưa đăng tin tuyển dụng nào."}
            </p>
            <Link
              to="/company/jobs/new"
              className="mt-4 inline-block rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
            >
              Đăng tin đầu tiên
            </Link>
          </div>
        )}

        {jobsQuery.isSuccess && jobsQuery.data.total > 0 && (
          <>
            <div className="space-y-3">
              {jobsQuery.data.items.map((job) => (
                <article
                  key={job.id}
                  className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <h2 className="break-words font-semibold">{job.title}</h2>
                      <p className="mt-1 break-words text-sm text-slate-600">
                        {job.location} ·{" "}
                        {JOB_TYPE_LABELS[job.job_type] ?? job.job_type} ·{" "}
                        {EXPERIENCE_LABELS[job.experience_level] ??
                          job.experience_level}{" "}
                        · {formatSalary(job)}
                      </p>
                      <p className="mt-1 break-words text-xs text-slate-500">
                        Đăng ngày {formatDate(job.created_at)}
                        {job.application_deadline &&
                          ` · Hạn nộp ${formatDate(job.application_deadline)}`}
                        {job.skills.length > 0 &&
                          ` · ${job.skills.map((s) => s.name).join(", ")}`}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 whitespace-nowrap rounded-full px-3 py-1 text-xs font-medium ${STATUS_STYLES[job.status]}`}
                    >
                      {JOB_STATUS_LABELS[job.status] ?? job.status}
                    </span>
                  </div>

                  <div className="mt-4 grid grid-cols-2 gap-2 text-sm sm:flex sm:flex-wrap">
                    {job.status === "published" && (
                      <Link
                        to={`/jobs/${job.id}`}
                        className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 px-3 py-2.5 text-center font-medium"
                      >
                        Xem công khai
                      </Link>
                    )}
                    <Link
                      to={`/company/jobs/${job.id}/applications`}
                      className="inline-flex min-h-11 items-center justify-center rounded-lg bg-indigo-50 px-3 py-2.5 text-center font-medium text-indigo-700"
                    >
                      Ứng viên
                    </Link>
                    <Link
                      to={`/company/jobs/${job.id}/edit`}
                      className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 px-3 py-2.5 text-center font-medium"
                    >
                      Sửa
                    </Link>
                    {job.status !== "published" ? (
                      <button
                        disabled={statusMutation.isPending}
                        onClick={() =>
                          statusMutation.mutate({
                            id: job.id,
                            nextStatus: "published",
                          })
                        }
                        className="min-h-11 rounded-lg bg-emerald-600 px-3 py-2.5 font-medium text-white disabled:opacity-60"
                      >
                        Đăng tin
                      </button>
                    ) : (
                      <button
                        disabled={statusMutation.isPending}
                        onClick={() =>
                          statusMutation.mutate({
                            id: job.id,
                            nextStatus: "closed",
                          })
                        }
                        className="min-h-11 rounded-lg bg-slate-700 px-3 py-2.5 font-medium text-white disabled:opacity-60"
                      >
                        Đóng tin
                      </button>
                    )}
                    <button
                      disabled={deleteMutation.isPending}
                      onClick={() => handleDelete(job)}
                      className="min-h-11 rounded-lg bg-red-50 px-3 py-2.5 font-medium text-red-700 disabled:opacity-60"
                    >
                      Xóa
                    </button>
                  </div>
                </article>
              ))}
            </div>

            <div className="mt-6 flex flex-wrap items-center justify-center gap-2 sm:gap-3">
              <button
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
                className="min-h-11 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium disabled:opacity-50 min-[420px]:flex-none sm:px-4 sm:text-base"
              >
                ← Trang trước
              </button>
              <span className="order-first w-full text-center text-sm text-slate-600 min-[420px]:order-none min-[420px]:w-auto">
                {page} / {totalPages}
              </span>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(page + 1)}
                className="min-h-11 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium disabled:opacity-50 min-[420px]:flex-none sm:px-4 sm:text-base"
              >
                Trang sau →
              </button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

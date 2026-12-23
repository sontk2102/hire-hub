import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  apiErrorMessage,
  fetchCandidateDashboard,
  fetchMyApplications,
  withdrawApplication,
} from "../api/applications";
import ApplicationStatusBadge, {
  APPLICATION_STATUS_LABELS,
} from "../components/ApplicationStatus";
import { formatDate } from "../components/JobCard";
import MessageButton from "../components/MessageButton";

const PAGE_SIZE = 10;

export default function CandidateApplicationsPage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const dashboardQuery = useQuery({
    queryKey: ["candidate-dashboard"],
    queryFn: fetchCandidateDashboard,
  });
  const applicationsQuery = useQuery({
    queryKey: ["my-applications", status, page],
    queryFn: () =>
      fetchMyApplications({ status, page, page_size: PAGE_SIZE }),
  });

  const withdrawMutation = useMutation({
    mutationFn: withdrawApplication,
    onSuccess: () => {
      setErrorMessage("");
      setNotice("Đã rút hồ sơ ứng tuyển.");
      queryClient.invalidateQueries({ queryKey: ["my-applications"] });
      queryClient.invalidateQueries({ queryKey: ["applied-job-ids"] });
      queryClient.invalidateQueries({ queryKey: ["candidate-dashboard"] });
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      queryClient.invalidateQueries({ queryKey: ["unread-count"] });
    },
    onError: (error) =>
      setErrorMessage(
        apiErrorMessage(error, "Không rút được hồ sơ, hãy thử lại."),
      ),
  });

  const totalPages = applicationsQuery.data
    ? Math.max(1, Math.ceil(applicationsQuery.data.total / PAGE_SIZE))
    : 1;

  // Clamp back to the last real page (hand-edited URL, or the last
  // item of a page was just deleted/withdrawn/unsaved).
  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);
  const dashboard = dashboardQuery.data;

  return (
    <section>
      <h1 className="break-words text-2xl font-bold sm:text-3xl">Hồ sơ ứng tuyển của tôi</h1>
      <p className="mt-2 text-slate-600">
        Theo dõi trạng thái các vị trí bạn đã nộp hồ sơ.
      </p>

      {dashboard && (
        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">Tổng hồ sơ đã nộp</p>
            <p className="mt-1 text-2xl font-bold sm:text-3xl">
              {dashboard.total_applications}
            </p>
          </div>
          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">Đang chờ / xem xét</p>
            <p className="mt-1 text-2xl font-bold sm:text-3xl">
              {(dashboard.applications_by_status.pending ?? 0) +
                (dashboard.applications_by_status.reviewing ?? 0)}
            </p>
          </div>
          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">Việc đã lưu</p>
            <p className="mt-1 text-2xl font-bold sm:text-3xl">{dashboard.saved_jobs}</p>
            <Link
              to="/candidate/saved-jobs"
              className="mt-1 inline-block py-1.5 text-sm font-medium text-indigo-600"
            >
              Xem việc đã lưu →
            </Link>
          </div>
          <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
            <p className="text-sm text-slate-500">CV PDF</p>
            <p className="mt-1 text-lg font-bold">
              {dashboard.has_cv ? "Đã tải lên ✓" : "Chưa có CV"}
            </p>
            <Link
              to="/profile"
              className="mt-1 inline-block py-1.5 text-sm font-medium text-indigo-600"
            >
              {dashboard.has_cv ? "Quản lý CV →" : "Tải CV lên →"}
            </Link>
          </div>
        </div>
      )}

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
          {Object.entries(APPLICATION_STATUS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>

      <div className="mt-6">
        {applicationsQuery.isLoading && (
          <div className="space-y-3" aria-label="Đang tải">
            {[1, 2, 3].map((item) => (
              <div
                key={item}
                className="h-28 animate-pulse rounded-2xl bg-slate-200"
              />
            ))}
          </div>
        )}

        {applicationsQuery.isError && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="text-red-600">Không tải được hồ sơ ứng tuyển.</p>
            <button
              onClick={() => applicationsQuery.refetch()}
              className="mt-4 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
            >
              Thử lại
            </button>
          </div>
        )}

        {applicationsQuery.isSuccess && applicationsQuery.data.total === 0 && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="font-medium">
              {status
                ? "Không có hồ sơ nào ở trạng thái này."
                : "Bạn chưa nộp hồ sơ vào vị trí nào."}
            </p>
            <Link
              to="/jobs"
              className="mt-4 inline-block rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
            >
              Tìm việc ngay
            </Link>
          </div>
        )}

        {applicationsQuery.isSuccess && applicationsQuery.data.total > 0 && (
          <>
            <div className="space-y-3">
              {applicationsQuery.data.items.map((application) => (
                <article
                  key={application.id}
                  className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <Link
                        to={`/jobs/${application.job.id}`}
                        className="break-words font-semibold hover:text-indigo-600"
                      >
                        {application.job.title}
                      </Link>
                      <p className="mt-1 break-words text-sm text-slate-600">
                        {application.job.company.name} ·{" "}
                        {application.job.location}
                      </p>
                      <p className="mt-1 break-words text-xs text-slate-500">
                        Nộp ngày {formatDate(application.created_at)}
                        {application.has_cv
                          ? " · Đã đính kèm CV khi nộp"
                          : " · Không đính kèm CV khi nộp"}
                      </p>
                    </div>
                    <ApplicationStatusBadge status={application.status} />
                  </div>
                  {application.cover_letter && (
                    <p className="mt-3 whitespace-pre-line break-words rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
                      {application.cover_letter}
                    </p>
                  )}
                  <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
                    <MessageButton
                      applicationId={application.id}
                      className="w-full sm:w-auto"
                    />
                  {application.status === "pending" && (
                    <button
                      disabled={withdrawMutation.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            `Rút hồ sơ khỏi vị trí "${application.job.title}"?`,
                          )
                        ) {
                          withdrawMutation.mutate(application.id);
                        }
                      }}
                      className="min-h-11 w-full rounded-lg bg-red-50 px-3 py-2.5 text-sm font-medium text-red-700 disabled:opacity-60 sm:w-auto"
                    >
                      Rút hồ sơ
                    </button>
                  )}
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

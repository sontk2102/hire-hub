import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiErrorMessage,
  downloadApplicantCv,
  fetchJobApplications,
  updateApplicationStatus,
} from "../api/applications";
import { fetchCompanyJob } from "../api/jobs";
import ApplicationStatusBadge, {
  APPLICATION_STATUS_LABELS,
  allowedStatusOptions,
} from "../components/ApplicationStatus";
import { formatDate } from "../components/JobCard";

const PAGE_SIZE = 10;

export default function CompanyApplicantsPage() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const jobQuery = useQuery({
    queryKey: ["company-job", id],
    queryFn: () => fetchCompanyJob(id),
  });
  const applicationsQuery = useQuery({
    queryKey: ["job-applications", id, status, page],
    queryFn: () =>
      fetchJobApplications(id, { status, page, page_size: PAGE_SIZE }),
  });

  const statusMutation = useMutation({
    mutationFn: ({ applicationId, nextStatus }) =>
      updateApplicationStatus(applicationId, nextStatus),
    onSuccess: (_data, variables) => {
      setErrorMessage("");
      setNotice(
        `Đã cập nhật trạng thái hồ sơ thành “${APPLICATION_STATUS_LABELS[variables.nextStatus]}”.`,
      );
      queryClient.invalidateQueries({ queryKey: ["job-applications", id] });
      queryClient.invalidateQueries({ queryKey: ["company-dashboard"] });
    },
    onError: (error) =>
      setErrorMessage(
        apiErrorMessage(error, "Không cập nhật được trạng thái, hãy thử lại."),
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

  return (
    <section>
      <Link to="/company/jobs" className="text-sm font-medium text-indigo-600">
        ← Tin tuyển dụng của tôi
      </Link>
      <h1 className="mt-3 text-3xl font-bold">Ứng viên</h1>
      <p className="mt-2 text-slate-600">
        {jobQuery.data
          ? `Hồ sơ ứng tuyển vị trí “${jobQuery.data.title}”.`
          : "Hồ sơ ứng tuyển cho tin này."}
      </p>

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

      <label className="mt-6 block max-w-xs text-sm font-medium">
        Trạng thái hồ sơ
        <select
          className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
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
          <div className="rounded-3xl bg-white p-8 text-center shadow-sm">
            <p className="text-red-600">
              {applicationsQuery.error?.response?.status === 404
                ? "Không tìm thấy tin tuyển dụng này, hoặc tin không thuộc về công ty của bạn."
                : "Không tải được danh sách ứng viên."}
            </p>
            <button
              onClick={() => applicationsQuery.refetch()}
              className="mt-4 rounded-lg bg-indigo-600 px-5 py-2.5 font-medium text-white"
            >
              Thử lại
            </button>
          </div>
        )}

        {applicationsQuery.isSuccess && applicationsQuery.data.total === 0 && (
          <div className="rounded-3xl bg-white p-8 text-center shadow-sm">
            <p className="font-medium">
              {status
                ? "Không có hồ sơ nào ở trạng thái này."
                : "Chưa có ứng viên nào nộp hồ sơ cho tin này."}
            </p>
          </div>
        )}

        {applicationsQuery.isSuccess && applicationsQuery.data.total > 0 && (
          <>
            <div className="space-y-3">
              {applicationsQuery.data.items.map((application) => (
                <article
                  key={application.id}
                  className="rounded-2xl bg-white p-5 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <Link
                        to={`/company/applications/${application.id}`}
                        className="font-semibold hover:text-indigo-600"
                      >
                        {application.candidate.full_name}
                      </Link>
                      <p className="mt-1 text-sm text-slate-600">
                        {application.candidate.email}
                        {application.candidate.headline &&
                          ` · ${application.candidate.headline}`}
                        {application.candidate.location &&
                          ` · ${application.candidate.location}`}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">
                        Nộp ngày {formatDate(application.created_at)} ·{" "}
                        {application.has_cv
                          ? `Có CV đính kèm khi nộp${application.cv_filename ? ` (${application.cv_filename})` : ""}`
                          : "Không có CV đính kèm khi nộp"}
                      </p>
                    </div>
                    <ApplicationStatusBadge status={application.status} />
                  </div>

                  {application.cover_letter && (
                    <p className="mt-3 line-clamp-3 whitespace-pre-line rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
                      {application.cover_letter}
                    </p>
                  )}

                  <div className="mt-4 flex flex-wrap items-end gap-2 text-sm">
                    <label className="font-medium">
                      Cập nhật trạng thái
                      <select
                        className="mt-1 block rounded-lg border border-slate-300 bg-white px-3 py-2"
                        value={application.status}
                        disabled={
                          statusMutation.isPending ||
                          allowedStatusOptions(application.status).length === 1
                        }
                        onChange={(event) =>
                          statusMutation.mutate({
                            applicationId: application.id,
                            nextStatus: event.target.value,
                          })
                        }
                      >
                        {allowedStatusOptions(application.status).map(
                          (value) => (
                            <option key={value} value={value}>
                              {APPLICATION_STATUS_LABELS[value]}
                            </option>
                          ),
                        )}
                      </select>
                    </label>
                    <Link
                      to={`/company/applications/${application.id}`}
                      className="rounded-lg border border-slate-300 px-3 py-2 font-medium"
                    >
                      Xem chi tiết
                    </Link>
                    {application.has_cv && (
                      <button
                        type="button"
                        onClick={() =>
                          downloadApplicantCv(application.id).catch(() =>
                            setErrorMessage(
                              "Không tải được CV của ứng viên, hãy thử lại.",
                            ),
                          )
                        }
                        className="rounded-lg bg-indigo-50 px-3 py-2 font-medium text-indigo-700"
                      >
                        Tải CV
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>

            <div className="mt-6 flex items-center justify-center gap-3">
              <button
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium disabled:opacity-50"
              >
                ← Trang trước
              </button>
              <span className="text-sm text-slate-600">
                {page} / {totalPages}
              </span>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(page + 1)}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium disabled:opacity-50"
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

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiErrorMessage,
  downloadApplicantCv,
  fetchCompanyApplication,
  updateApplicationStatus,
} from "../api/applications";
import ApplicationStatusBadge, {
  APPLICATION_STATUS_LABELS,
  allowedStatusOptions,
} from "../components/ApplicationStatus";
import { formatDate } from "../components/JobCard";
import MessageButton from "../components/MessageButton";

export default function CompanyApplicationDetailPage() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const applicationQuery = useQuery({
    queryKey: ["company-application", id],
    queryFn: () => fetchCompanyApplication(id),
  });

  const statusMutation = useMutation({
    mutationFn: (nextStatus) => updateApplicationStatus(id, nextStatus),
    onSuccess: (_data, nextStatus) => {
      setErrorMessage("");
      setNotice(
        `Đã cập nhật trạng thái hồ sơ thành “${APPLICATION_STATUS_LABELS[nextStatus]}”.`,
      );
      queryClient.invalidateQueries({ queryKey: ["company-application", id] });
      queryClient.invalidateQueries({ queryKey: ["job-applications"] });
      queryClient.invalidateQueries({ queryKey: ["company-dashboard"] });
    },
    onError: (error) =>
      setErrorMessage(
        apiErrorMessage(error, "Không cập nhật được trạng thái, hãy thử lại."),
      ),
  });

  if (applicationQuery.isLoading) {
    return <div className="h-64 animate-pulse rounded-3xl bg-slate-200" />;
  }

  if (applicationQuery.isError) {
    const status = applicationQuery.error?.response?.status;
    return (
      <section className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
        <h1 className="text-2xl font-bold">
          {status === 404
            ? "Không tìm thấy hồ sơ"
            : "Không tải được hồ sơ"}
        </h1>
        <Link
          to="/company/dashboard"
          className="mt-5 inline-block rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
        >
          ← Về dashboard
        </Link>
      </section>
    );
  }

  const application = applicationQuery.data;

  return (
    <article className="rounded-3xl bg-white p-5 shadow-sm sm:p-8">
      <Link
        to={`/company/jobs/${application.job.id}/applications`}
        className="text-sm font-medium text-indigo-600"
      >
        ← Danh sách ứng viên
      </Link>

      <div className="mt-4 flex flex-col items-start justify-between gap-3 sm:flex-row sm:flex-wrap">
        <div className="min-w-0">
          <h1 className="break-words text-2xl font-bold sm:text-3xl">
            {application.candidate.full_name}
                        {application.candidate.is_premium && (
                          <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800">
                            PREMIUM
                          </span>
                        )}
          </h1>
          <p className="mt-2 break-words text-slate-600">
            Ứng tuyển vị trí “{application.job.title}” ·{" "}
            {application.job.company.name}
          </p>
        </div>
        <ApplicationStatusBadge status={application.status} />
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

      <dl className="mt-6 grid gap-4 rounded-2xl bg-slate-50 p-4 text-sm min-[420px]:grid-cols-2 sm:p-5">
        <div>
          <dt className="text-slate-500">Email</dt>
          <dd className="mt-1 break-all font-medium">{application.candidate.email}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Ngày nộp</dt>
          <dd className="mt-1 font-medium">
            {formatDate(application.created_at)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Tiêu đề nghề nghiệp</dt>
          <dd className="mt-1 font-medium">
            {application.candidate.headline ?? "Chưa cập nhật"}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Địa điểm</dt>
          <dd className="mt-1 font-medium">
            {application.candidate.location ?? "Chưa cập nhật"}
          </dd>
        </div>
      </dl>

      <div className="mt-6">
        <h2 className="font-semibold">Thư ứng tuyển</h2>
        <p className="mt-2 whitespace-pre-line break-words text-slate-700">
          {application.cover_letter || "Ứng viên không gửi thư ứng tuyển."}
        </p>
      </div>

      <div className="mt-6 flex flex-col items-stretch gap-3 sm:flex-row sm:flex-wrap sm:items-end">
        <label className="text-sm font-medium sm:min-w-52">
          Trạng thái hồ sơ
          <select
            className="mt-1 block min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
            value={application.status}
            disabled={
              statusMutation.isPending ||
              allowedStatusOptions(application.status).length === 1
            }
            onChange={(event) => statusMutation.mutate(event.target.value)}
          >
            {allowedStatusOptions(application.status).map((value) => (
              <option key={value} value={value}>
                {APPLICATION_STATUS_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
        <MessageButton
          applicationId={application.id}
          className="w-full sm:w-auto"
        />
        {application.has_cv ? (
          <button
            type="button"
            onClick={() =>
              downloadApplicantCv(application.id).catch(() =>
                setErrorMessage("Không tải được CV của ứng viên, hãy thử lại."),
              )
            }
            className="min-h-11 break-words rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
          >
            Tải CV đính kèm khi nộp
            {application.cv_filename ? ` (${application.cv_filename})` : ""}
          </button>
        ) : (
          <p className="rounded-lg bg-amber-50 px-4 py-2.5 text-sm text-amber-700">
            Ứng viên không đính kèm CV khi nộp hồ sơ này.
          </p>
        )}
      </div>
    </article>
  );
}

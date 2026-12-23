import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiErrorMessage,
  applyToJob,
  fetchAppliedJobIds,
  fetchCvMetadata,
} from "../api/applications";
import { fetchJob } from "../api/jobs";
import CvManager from "../components/CvManager";
import SaveJobButton from "../components/SaveJobButton";
import { useAuth } from "../features/auth/AuthContext";
import {
  EXPERIENCE_LABELS,
  JOB_TYPE_LABELS,
  formatDate,
  formatSalary,
} from "../components/JobCard";

function ApplySection({ job }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [coverLetter, setCoverLetter] = useState("");
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const isCandidate = user?.role === "candidate";

  const appliedQuery = useQuery({
    queryKey: ["applied-job-ids"],
    queryFn: fetchAppliedJobIds,
    enabled: isCandidate,
  });
  const cvQuery = useQuery({
    queryKey: ["candidate-cv"],
    queryFn: fetchCvMetadata,
    enabled: isCandidate,
    retry: false,
  });
  const hasApplied = appliedQuery.data?.includes(job.id) ?? false;
  const hasCv = cvQuery.isSuccess;
  // Backend compares against the UTC date and still accepts
  // applications on the deadline day itself.
  const isExpired =
    job.application_deadline != null &&
    new Date().toISOString().slice(0, 10) > job.application_deadline;

  const applyMutation = useMutation({
    mutationFn: () => applyToJob(job.id, coverLetter),
    onSuccess: () => {
      setErrorMessage("");
      setNotice(
        "Đã nộp hồ sơ thành công. Bạn có thể theo dõi trạng thái ở trang Hồ sơ ứng tuyển.",
      );
      queryClient.invalidateQueries({ queryKey: ["applied-job-ids"] });
      queryClient.invalidateQueries({ queryKey: ["my-applications"] });
      queryClient.invalidateQueries({ queryKey: ["candidate-dashboard"] });
    },
    onError: (error) => {
      const detail = error?.response?.data?.detail ?? "";
      if (error?.response?.status === 409 && detail.includes("deadline")) {
        setErrorMessage(
          "Tin này đã hết hạn nộp hồ sơ nên không thể ứng tuyển nữa.",
        );
      } else if (error?.response?.status === 409) {
        setErrorMessage("Bạn đã nộp hồ sơ cho vị trí này rồi.");
        queryClient.invalidateQueries({ queryKey: ["applied-job-ids"] });
      } else {
        setErrorMessage(
          apiErrorMessage(error, "Nộp hồ sơ thất bại, hãy thử lại."),
        );
      }
    },
  });

  if (!user) {
    return (
      <div className="mt-8 rounded-2xl border border-slate-200 p-4 sm:p-5">
        <h2 className="font-semibold">Nộp hồ sơ</h2>
        <p className="mt-2 text-sm text-slate-600">
          Đăng nhập bằng tài khoản ứng viên để nộp hồ sơ và lưu việc làm này.
        </p>
        <Link
          to="/login"
          className="mt-4 block rounded-lg bg-indigo-600 px-5 py-3 text-center font-medium text-white sm:inline-block"
        >
          Đăng nhập để nộp hồ sơ
        </Link>
      </div>
    );
  }

  if (!isCandidate) {
    return (
      <div className="mt-8 break-words rounded-2xl border border-slate-200 p-4 text-sm text-slate-600 sm:p-5">
        Bạn đang đăng nhập bằng tài khoản công ty nên không thể nộp hồ sơ.
        Hãy xem ứng viên của tin này ở trang quản lý tin.
      </div>
    );
  }

  return (
    <div className="mt-8 rounded-2xl border border-slate-200 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Nộp hồ sơ</h2>
        <SaveJobButton jobId={job.id} />
      </div>

      {notice && (
        <p className="mt-4 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {notice}{" "}
          <Link to="/candidate/applications" className="font-medium underline">
            Xem hồ sơ của tôi
          </Link>
        </p>
      )}
      {errorMessage && (
        <p className="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          {errorMessage}
        </p>
      )}

      {appliedQuery.isLoading ? (
        <p className="mt-4 text-sm text-slate-500">
          Đang kiểm tra trạng thái ứng tuyển...
        </p>
      ) : hasApplied ? (
        <p className="mt-4 text-sm text-slate-600">
          Bạn đã nộp hồ sơ cho vị trí này.{" "}
          <Link
            to="/candidate/applications"
            className="font-medium text-indigo-600"
          >
            Theo dõi trạng thái hồ sơ →
          </Link>
        </p>
      ) : isExpired ? (
        <p className="mt-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Tin này đã hết hạn nộp hồ sơ
          {job.application_deadline
            ? ` (hạn nộp ${formatDate(job.application_deadline)})`
            : ""}
          . Bạn vẫn có thể lưu việc để tham khảo, nhưng không thể nộp hồ
          sơ nữa.
        </p>
      ) : (
        <form
          className="mt-4"
          onSubmit={(event) => {
            event.preventDefault();
            setNotice("");
            setErrorMessage("");
            applyMutation.mutate();
          }}
        >
          <div className="mb-4">
            <CvManager compact />
            {!hasCv && cvQuery.isError && (
              <p className="mt-2 text-sm text-amber-700">
                Bạn vẫn có thể nộp hồ sơ ngay, nhưng nên tải CV lên trước
                khi nộp: CV đính kèm hồ sơ là bản tại thời điểm nộp, tải
                lên sau sẽ không bổ sung được cho hồ sơ này.
              </p>
            )}
          </div>
          <label className="block text-sm font-medium">
            Thư ứng tuyển (không bắt buộc)
            <textarea
              rows={5}
              maxLength={5000}
              value={coverLetter}
              onChange={(event) => setCoverLetter(event.target.value)}
              placeholder="Giới thiệu ngắn gọn vì sao bạn phù hợp với vị trí này..."
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2.5"
            />
          </label>
          <button
            disabled={applyMutation.isPending}
            className="mt-4 w-full rounded-lg bg-indigo-600 px-6 py-3 font-medium text-white disabled:opacity-60 sm:w-auto"
          >
            {applyMutation.isPending ? "Đang nộp hồ sơ..." : "Nộp hồ sơ"}
          </button>
        </form>
      )}
    </div>
  );
}

export default function JobDetailPage() {
  const { id } = useParams();
  const { data: job, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["job", id],
    queryFn: () => fetchJob(id),
  });

  if (isLoading) {
    return <div className="h-64 animate-pulse rounded-3xl bg-slate-200" />;
  }

  if (isError) {
    const notFound = error?.response?.status === 404;
    return (
      <section className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
        <h1 className="text-2xl font-bold">
          {notFound ? "Không tìm thấy việc làm" : "Không tải được việc làm"}
        </h1>
        <p className="mt-2 break-words text-slate-600">
          {notFound
            ? "Tin này có thể đã đóng hoặc không còn tồn tại."
            : "Hãy kiểm tra backend rồi thử lại."}
        </p>
        <div className="mt-5 flex flex-col justify-center gap-3 min-[420px]:flex-row">
          {!notFound && (
            <button
              onClick={() => refetch()}
              className="rounded-lg bg-indigo-600 px-5 py-3 text-center font-medium text-white"
            >
              Thử lại
            </button>
          )}
          <Link
            to="/jobs"
            className="rounded-lg border border-slate-300 px-5 py-3 text-center font-medium"
          >
            ← Về danh sách việc làm
          </Link>
        </div>
      </section>
    );
  }

  return (
    <article className="rounded-3xl bg-white p-5 shadow-sm sm:p-8">
      <Link to="/jobs" className="text-sm font-medium text-indigo-600">
        ← Danh sách việc làm
      </Link>

      <div className="mt-4 flex flex-col items-start justify-between gap-3 sm:flex-row sm:flex-wrap">
        <div className="min-w-0">
          <h1 className="break-words text-2xl font-bold sm:text-3xl">{job.title}</h1>
          <p className="mt-2 break-words text-slate-600">
            {job.company.name} · {job.location}
          </p>
        </div>
        <div className="flex w-full flex-col items-start gap-2 sm:w-auto sm:items-end">
          <span className="max-w-full break-words rounded-full bg-emerald-50 px-3 py-1 text-sm font-medium text-emerald-700">
            {formatSalary(job)}
          </span>
          <SaveJobButton jobId={job.id} />
        </div>
      </div>

      <dl className="mt-6 grid gap-4 rounded-2xl bg-slate-50 p-4 text-sm min-[420px]:grid-cols-2 sm:p-5 lg:grid-cols-4">
        <div>
          <dt className="text-slate-500">Loại hình</dt>
          <dd className="mt-1 font-medium">
            {JOB_TYPE_LABELS[job.job_type] ?? job.job_type}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Kinh nghiệm</dt>
          <dd className="mt-1 font-medium">
            {EXPERIENCE_LABELS[job.experience_level] ??
              job.experience_level}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Ngày đăng</dt>
          <dd className="mt-1 font-medium">{formatDate(job.created_at)}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Hạn nộp hồ sơ</dt>
          <dd className="mt-1 font-medium">
            {formatDate(job.application_deadline) ?? "Không giới hạn"}
          </dd>
        </div>
      </dl>

      {job.skills.length > 0 && (
        <div className="mt-6">
          <h2 className="font-semibold">Kỹ năng yêu cầu</h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {job.skills.map((skill) => (
              <Link
                key={skill.id}
                to={`/jobs?skill=${encodeURIComponent(skill.name)}`}
                className="inline-flex min-h-9 max-w-full items-center break-words rounded-full bg-indigo-50 px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-100"
              >
                {skill.name}
              </Link>
            ))}
          </div>
        </div>
      )}

      <div className="mt-6">
        <h2 className="font-semibold">Mô tả công việc</h2>
        {job.description.split(/\n+/).map((paragraph, index) => (
          <p key={index} className="mt-2 whitespace-pre-line break-words text-slate-700">
            {paragraph}
          </p>
        ))}
      </div>

      <ApplySection job={job} />
    </article>
  );
}

import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { fetchJob } from "../api/jobs";
import {
  EXPERIENCE_LABELS,
  JOB_TYPE_LABELS,
  formatDate,
  formatSalary,
} from "../components/JobCard";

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
      <section className="rounded-3xl bg-white p-8 text-center shadow-sm">
        <h1 className="text-2xl font-bold">
          {notFound ? "Không tìm thấy việc làm" : "Không tải được việc làm"}
        </h1>
        <p className="mt-2 text-slate-600">
          {notFound
            ? "Tin này có thể đã đóng hoặc không còn tồn tại."
            : "Hãy kiểm tra backend rồi thử lại."}
        </p>
        <div className="mt-5 flex justify-center gap-3">
          {!notFound && (
            <button
              onClick={() => refetch()}
              className="rounded-lg bg-indigo-600 px-5 py-2.5 font-medium text-white"
            >
              Thử lại
            </button>
          )}
          <Link
            to="/jobs"
            className="rounded-lg border border-slate-300 px-5 py-2.5 font-medium"
          >
            ← Về danh sách việc làm
          </Link>
        </div>
      </section>
    );
  }

  return (
    <article className="rounded-3xl bg-white p-8 shadow-sm">
      <Link to="/jobs" className="text-sm font-medium text-indigo-600">
        ← Danh sách việc làm
      </Link>

      <div className="mt-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold">{job.title}</h1>
          <p className="mt-2 text-slate-600">
            {job.company.name} · {job.location}
          </p>
        </div>
        <span className="rounded-full bg-emerald-50 px-3 py-1 text-sm font-medium text-emerald-700">
          {formatSalary(job)}
        </span>
      </div>

      <dl className="mt-6 grid gap-4 rounded-2xl bg-slate-50 p-5 text-sm sm:grid-cols-2 lg:grid-cols-4">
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
                className="rounded-full bg-indigo-50 px-3 py-1 text-sm text-indigo-700 hover:bg-indigo-100"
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
          <p key={index} className="mt-2 whitespace-pre-line text-slate-700">
            {paragraph}
          </p>
        ))}
      </div>

      <div className="mt-8 rounded-2xl border border-dashed border-slate-300 p-5 text-sm text-slate-600">
        Tính năng nộp hồ sơ và lưu việc sẽ có ở giai đoạn tiếp theo của
        project (Tuần 3).
      </div>
    </article>
  );
}

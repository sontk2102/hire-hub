import { Link } from "react-router-dom";
import SaveJobButton from "./SaveJobButton";

export const JOB_TYPE_LABELS = {
  full_time: "Toàn thời gian",
  part_time: "Bán thời gian",
  remote: "Remote",
  internship: "Thực tập",
};

export const EXPERIENCE_LABELS = {
  intern: "Intern",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
};

export const JOB_STATUS_LABELS = {
  draft: "Nháp",
  published: "Đang tuyển",
  closed: "Đã đóng",
};

function formatMillion(value) {
  const millions = value / 1_000_000;
  return Number.isInteger(millions)
    ? String(millions)
    : millions.toFixed(1).replace(".", ",");
}

export function formatSalary(job) {
  if (job.salary_min != null && job.salary_max != null) {
    return `${formatMillion(job.salary_min)}–${formatMillion(job.salary_max)} triệu VND/tháng`;
  }
  if (job.salary_min != null) {
    return `Từ ${formatMillion(job.salary_min)} triệu VND/tháng`;
  }
  if (job.salary_max != null) {
    return `Đến ${formatMillion(job.salary_max)} triệu VND/tháng`;
  }
  return "Lương thỏa thuận";
}

export function formatDate(value) {
  if (!value) return null;
  return new Date(value).toLocaleDateString("vi-VN");
}

export default function JobCard({ job }) {
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link
            to={`/jobs/${job.id}`}
            className="text-lg font-semibold hover:text-indigo-600"
          >
            {job.title}
          </Link>
          <p className="mt-1 text-sm text-slate-600">
            {job.company.name} · {job.location}
          </p>
        </div>
        <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
          {JOB_TYPE_LABELS[job.job_type] ?? job.job_type}
        </span>
      </div>

      <p className="mt-3 line-clamp-2 text-sm text-slate-600">
        {job.description}
      </p>

      <div className="mt-4 flex flex-wrap gap-2">
        {job.skills.map((skill) => (
          <span
            key={skill.id}
            className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700"
          >
            {skill.name}
          </span>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium text-emerald-700">
          {formatSalary(job)}
        </span>
        <span className="text-slate-500">
          {EXPERIENCE_LABELS[job.experience_level] ?? job.experience_level}
          {job.application_deadline &&
            ` · Hạn nộp ${formatDate(job.application_deadline)}`}
        </span>
      </div>
      <div className="mt-4 flex justify-end">
        <SaveJobButton jobId={job.id} />
      </div>
    </article>
  );
}

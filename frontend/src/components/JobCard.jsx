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
    <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-indigo-300 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <Link
            to={`/jobs/${job.id}`}
            className="break-words text-lg font-semibold hover:text-indigo-600"
          >
            {job.title}
          </Link>
          <p className="mt-1 break-words text-sm text-slate-600">
            {job.company.name} · {job.location}
            {job.company_is_premium && (
              <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800">
                PREMIUM
              </span>
            )}
          </p>
        </div>
        <span className="flex shrink-0 flex-col items-end gap-1">
          <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            {JOB_TYPE_LABELS[job.job_type] ?? job.job_type}
          </span>
          {job.is_featured && (
            <span className="rounded-full bg-amber-500 px-3 py-1 text-xs font-bold text-white">
              ★ Nổi bật
            </span>
          )}
          {job.match_score != null && (
            <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-800">
              Phù hợp {job.match_score}%
            </span>
          )}
        </span>
      </div>

      <p className="mt-3 line-clamp-2 break-words text-sm text-slate-600">
        {job.description}
      </p>

      <div className="mt-4 flex flex-wrap gap-2">
        {job.skills.map((skill) => (
          <span
            key={skill.id}
            className="max-w-full break-words rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700"
          >
            {skill.name}
          </span>
        ))}
      </div>

      <div className="mt-4 flex flex-col items-start gap-1 text-sm min-[420px]:flex-row min-[420px]:flex-wrap min-[420px]:items-center min-[420px]:justify-between min-[420px]:gap-2">
        <span className="font-medium text-emerald-700">
          {formatSalary(job)}
        </span>
        <span className="text-slate-500">
          {EXPERIENCE_LABELS[job.experience_level] ?? job.experience_level}
          {job.application_deadline &&
            ` · Hạn nộp ${formatDate(job.application_deadline)}`}
        </span>
      </div>
      {job.match_score != null && (job.matched_skills?.length > 0 || job.missing_skills?.length > 0) && (
        <p className="mt-3 break-words text-xs text-slate-600">
          {job.matched_skills?.length > 0 && (
            <span className="text-emerald-700">
              Khớp: {job.matched_skills.join(", ")}.{" "}
            </span>
          )}
          {job.missing_skills?.length > 0 && (
            <span>Còn thiếu: {job.missing_skills.join(", ")}.</span>
          )}
        </p>
      )}
      <div className="mt-4 flex sm:justify-end">
        <SaveJobButton jobId={job.id} />
      </div>
    </article>
  );
}

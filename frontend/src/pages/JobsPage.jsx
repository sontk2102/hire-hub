import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { fetchJobs, fetchSkills } from "../api/jobs";
import JobCard, {
  EXPERIENCE_LABELS,
  JOB_TYPE_LABELS,
} from "../components/JobCard";

const PAGE_SIZE = 6;
const FILTER_KEYS = [
  "search",
  "location",
  "job_type",
  "experience_level",
  "skill",
  "salary_min",
];

const SALARY_OPTIONS = [
  { value: "", label: "Mọi mức lương" },
  { value: "10000000", label: "Từ 10 triệu" },
  { value: "20000000", label: "Từ 20 triệu" },
  { value: "30000000", label: "Từ 30 triệu" },
  { value: "40000000", label: "Từ 40 triệu" },
];

function filtersFromParams(params) {
  return Object.fromEntries(
    FILTER_KEYS.map((key) => [key, params.get(key) ?? ""]),
  );
}

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm";

export default function JobsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [form, setForm] = useState(() => filtersFromParams(searchParams));

  const page = Math.max(1, Number(searchParams.get("page")) || 1);
  const activeFilters = filtersFromParams(searchParams);

  useEffect(() => {
    setForm(filtersFromParams(searchParams));
  }, [searchParams]);

  const jobsQuery = useQuery({
    queryKey: ["jobs", activeFilters, page],
    queryFn: () =>
      fetchJobs({ ...activeFilters, page, page_size: PAGE_SIZE }),
  });

  const skillsQuery = useQuery({
    queryKey: ["skills"],
    queryFn: fetchSkills,
  });

  function applyFilters(event) {
    event.preventDefault();
    const next = new URLSearchParams();
    for (const key of FILTER_KEYS) {
      if (form[key]) next.set(key, form[key]);
    }
    setSearchParams(next);
  }

  function clearFilters() {
    setForm(filtersFromParams(new URLSearchParams()));
    setSearchParams(new URLSearchParams());
  }

  function goToPage(nextPage) {
    const next = new URLSearchParams(searchParams);
    if (nextPage <= 1) next.delete("page");
    else next.set("page", String(nextPage));
    setSearchParams(next);
  }

  const totalPages = jobsQuery.data
    ? Math.max(1, Math.ceil(jobsQuery.data.total / PAGE_SIZE))
    : 1;

  useEffect(() => {
    if (jobsQuery.data && page > totalPages) {
      const next = new URLSearchParams(searchParams);
      if (totalPages <= 1) next.delete("page");
      else next.set("page", String(totalPages));
      setSearchParams(next, { replace: true });
    }
  }, [jobsQuery.data, page, totalPages, searchParams, setSearchParams]);
  const hasActiveFilters = FILTER_KEYS.some((key) => activeFilters[key]);

  return (
    <section>
      <h1 className="break-words text-2xl font-bold sm:text-3xl">Việc làm</h1>
      <p className="mt-2 text-slate-600">
        Tìm việc theo từ khóa, địa điểm, kỹ năng và mức lương.
      </p>

      <form
        onSubmit={applyFilters}
        className="mt-6 grid gap-3 rounded-3xl bg-white p-4 shadow-sm sm:grid-cols-2 sm:p-5 lg:grid-cols-3"
      >
        <label className="text-sm font-medium">
          Từ khóa
          <input
            className={`${inputClass} mt-1`}
            placeholder="React, Python, tên công ty..."
            value={form.search}
            onChange={(e) => setForm({ ...form, search: e.target.value })}
          />
        </label>
        <label className="text-sm font-medium">
          Địa điểm
          <input
            className={`${inputClass} mt-1`}
            placeholder="TP. Hồ Chí Minh, Remote..."
            value={form.location}
            onChange={(e) => setForm({ ...form, location: e.target.value })}
          />
        </label>
        <label className="text-sm font-medium">
          Kỹ năng
          <select
            className={`${inputClass} mt-1`}
            value={form.skill}
            onChange={(e) => setForm({ ...form, skill: e.target.value })}
          >
            <option value="">Tất cả kỹ năng</option>
            {(skillsQuery.data ?? []).map((skill) => (
              <option key={skill.id} value={skill.name}>
                {skill.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Loại hình
          <select
            className={`${inputClass} mt-1`}
            value={form.job_type}
            onChange={(e) => setForm({ ...form, job_type: e.target.value })}
          >
            <option value="">Tất cả</option>
            {Object.entries(JOB_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Kinh nghiệm
          <select
            className={`${inputClass} mt-1`}
            value={form.experience_level}
            onChange={(e) =>
              setForm({ ...form, experience_level: e.target.value })
            }
          >
            <option value="">Tất cả</option>
            {Object.entries(EXPERIENCE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium">
          Mức lương
          <select
            className={`${inputClass} mt-1`}
            value={form.salary_min}
            onChange={(e) =>
              setForm({ ...form, salary_min: e.target.value })
            }
          >
            {SALARY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <div className="flex flex-col gap-3 min-[420px]:flex-row min-[420px]:items-end sm:col-span-2 lg:col-span-3">
          <button className="min-h-11 w-full rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white min-[420px]:w-auto">
            Tìm kiếm
          </button>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="min-h-11 w-full rounded-lg border border-slate-300 px-5 py-3 font-medium min-[420px]:w-auto"
            >
              Xóa bộ lọc
            </button>
          )}
        </div>
      </form>

      <div className="mt-8">
        {jobsQuery.isLoading && (
          <div className="grid gap-4 md:grid-cols-2" aria-label="Đang tải">
            {[1, 2, 3, 4].map((item) => (
              <div
                key={item}
                className="h-44 animate-pulse rounded-2xl bg-slate-200"
              />
            ))}
          </div>
        )}

        {jobsQuery.isError && (
          <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
            <p className="text-red-600">
              Không tải được danh sách việc làm. Hãy kiểm tra backend rồi
              thử lại.
            </p>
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
            <p className="font-medium">Không tìm thấy việc làm phù hợp.</p>
            <p className="mt-1 text-sm text-slate-500">
              Thử nới lỏng bộ lọc hoặc xóa từ khóa tìm kiếm.
            </p>
            {hasActiveFilters && (
              <button
                onClick={clearFilters}
                className="mt-4 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
              >
                Xóa bộ lọc
              </button>
            )}
          </div>
        )}

        {jobsQuery.isSuccess && jobsQuery.data.total > 0 && (
          <>
            <p className="text-sm text-slate-500">
              Tìm thấy {jobsQuery.data.total} việc làm · Trang {page}/
              {totalPages}
            </p>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {jobsQuery.data.items.map((job) => (
                <JobCard key={job.id} job={job} />
              ))}
            </div>
            <div className="mt-6 flex flex-wrap items-center justify-center gap-2 sm:gap-3">
              <button
                disabled={page <= 1}
                onClick={() => goToPage(page - 1)}
                className="min-h-11 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium disabled:opacity-50 min-[420px]:flex-none sm:px-4 sm:text-base"
              >
                ← Trang trước
              </button>
              <span className="order-first w-full text-center text-sm text-slate-600 min-[420px]:order-none min-[420px]:w-auto">
                {page} / {totalPages}
              </span>
              <button
                disabled={page >= totalPages}
                onClick={() => goToPage(page + 1)}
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

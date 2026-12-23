import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { fetchJobs, fetchSkills } from "../api/jobs";
import {
  createSavedSearch,
  deleteSavedSearch,
  fetchRecommendedJobs,
  fetchSavedSearches,
  updateSavedSearch,
} from "../api/billing";
import JobCard, {
  EXPERIENCE_LABELS,
  JOB_TYPE_LABELS,
} from "../components/JobCard";
import { useAuth } from "../features/auth/AuthContext";

const PAGE_SIZE = 6;
const FILTER_KEYS = [
  "search",
  "location",
  "job_type",
  "experience_level",
  "skill",
  "salary_min",
  "salary_max",
  "posted_within",
  "company",
  "skills",
  "skill_match",
  "sort",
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
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isPremiumCandidate = user?.role === "candidate" && user?.is_premium;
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

  const savedSearchesQuery = useQuery({
    queryKey: ["saved-searches"],
    queryFn: fetchSavedSearches,
    enabled: Boolean(isPremiumCandidate),
  });
  const recommendedQuery = useQuery({
    queryKey: ["recommended-jobs"],
    queryFn: () => fetchRecommendedJobs({ page_size: 4 }),
    enabled: Boolean(isPremiumCandidate),
  });
  const saveSearchMutation = useMutation({
    mutationFn: () =>
      createSavedSearch({
        name:
          window.prompt("Tên bộ lọc đã lưu:", form.search || "Bộ lọc của tôi") ??
          "",
        filters: Object.fromEntries(
          Object.entries(form).filter(([, value]) => value),
        ),
        alert_enabled: true,
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["saved-searches"] }),
  });
  const toggleAlertMutation = useMutation({
    mutationFn: (item) =>
      updateSavedSearch(item.id, { alert_enabled: !item.alert_enabled }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["saved-searches"] }),
  });
  const deleteSearchMutation = useMutation({
    mutationFn: deleteSavedSearch,
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["saved-searches"] }),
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

        <fieldset
          disabled={!isPremiumCandidate}
          className="grid gap-3 rounded-2xl border border-amber-200 bg-amber-50/60 p-4 disabled:opacity-60 sm:col-span-2 sm:grid-cols-2 lg:col-span-3 lg:grid-cols-3"
        >
          <legend className="px-2 text-sm font-bold text-amber-900">
            Tìm kiếm nâng cao{" "}
            <span className="rounded-full bg-amber-500 px-2 py-0.5 text-[11px] font-bold text-white">
              PREMIUM
            </span>
          </legend>
          <label className="text-sm font-medium">
            Lương tối đa
            <select
              className={`${inputClass} mt-1`}
              value={form.salary_max}
              onChange={(e) => setForm({ ...form, salary_max: e.target.value })}
            >
              <option value="">Không giới hạn</option>
              <option value="20000000">Đến 20 triệu</option>
              <option value="30000000">Đến 30 triệu</option>
              <option value="50000000">Đến 50 triệu</option>
              <option value="100000000">Đến 100 triệu</option>
            </select>
          </label>
          <label className="text-sm font-medium">
            Ngày đăng
            <select
              className={`${inputClass} mt-1`}
              value={form.posted_within}
              onChange={(e) => setForm({ ...form, posted_within: e.target.value })}
            >
              <option value="">Mọi thời gian</option>
              <option value="24h">24 giờ qua</option>
              <option value="7d">7 ngày qua</option>
              <option value="30d">30 ngày qua</option>
            </select>
          </label>
          <label className="text-sm font-medium">
            Công ty
            <input
              className={`${inputClass} mt-1`}
              placeholder="Tên công ty..."
              value={form.company}
              onChange={(e) => setForm({ ...form, company: e.target.value })}
            />
          </label>
          <label className="text-sm font-medium">
            Nhiều kỹ năng (cách nhau dấu phẩy)
            <input
              className={`${inputClass} mt-1`}
              placeholder="React, TypeScript, Docker"
              value={form.skills}
              onChange={(e) => setForm({ ...form, skills: e.target.value })}
            />
          </label>
          <label className="text-sm font-medium">
            Khớp kỹ năng
            <select
              className={`${inputClass} mt-1`}
              value={form.skill_match}
              onChange={(e) => setForm({ ...form, skill_match: e.target.value })}
            >
              <option value="">Bất kỳ kỹ năng nào</option>
              <option value="any">Khớp ít nhất một</option>
              <option value="all">Khớp tất cả</option>
            </select>
          </label>
          <label className="text-sm font-medium">
            Sắp xếp
            <select
              className={`${inputClass} mt-1`}
              value={form.sort}
              onChange={(e) => setForm({ ...form, sort: e.target.value })}
            >
              <option value="">Mới nhất</option>
              <option value="relevance">Phù hợp nhất</option>
              <option value="match">Điểm phù hợp kỹ năng</option>
              <option value="salary_desc">Lương cao nhất</option>
              <option value="salary_asc">Lương thấp nhất</option>
            </select>
          </label>
          {!isPremiumCandidate && (
            <p className="text-sm text-amber-900 sm:col-span-2 lg:col-span-3">
              Bộ lọc nâng cao, điểm phù hợp và cảnh báo job mới dành cho
              Candidate Premium.{" "}
              <Link to="/premium" className="font-bold underline">
                Nâng cấp Premium
              </Link>
            </p>
          )}
        </fieldset>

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
          {isPremiumCandidate && (
            <button
              type="button"
              onClick={() => saveSearchMutation.mutate()}
              disabled={saveSearchMutation.isPending}
              className="min-h-11 w-full rounded-lg border border-amber-400 bg-amber-50 px-5 py-3 font-medium text-amber-900 disabled:opacity-50 min-[420px]:w-auto"
            >
              Lưu bộ lọc + nhận thông báo
            </button>
          )}
        </div>
      </form>

      {isPremiumCandidate && (savedSearchesQuery.data?.length ?? 0) > 0 && (
        <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
          <h2 className="font-bold">Bộ lọc đã lưu</h2>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {savedSearchesQuery.data.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span className="min-w-0 break-words">
                  <strong>{item.name}</strong>
                  <span className="block text-slate-500">
                    {Object.entries(item.filters).map(([k, v]) => `${k}: ${v}`).join(" · ") || "Tất cả việc làm"}
                  </span>
                </span>
                <span className="flex gap-2">
                  <button
                    onClick={() => toggleAlertMutation.mutate(item)}
                    className="min-h-11 rounded-lg border border-slate-300 px-3 py-2 font-medium"
                  >
                    {item.alert_enabled ? "Tắt thông báo" : "Bật thông báo"}
                  </button>
                  <button
                    onClick={() => deleteSearchMutation.mutate(item.id)}
                    className="min-h-11 rounded-lg border border-red-300 px-3 py-2 font-medium text-red-700"
                  >
                    Xóa
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {isPremiumCandidate && (recommendedQuery.data?.items?.length ?? 0) > 0 && (
        <div className="mt-8">
          <h2 className="text-xl font-bold">Gợi ý phù hợp với hồ sơ của bạn</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {recommendedQuery.data.items.map((job) => (
              <JobCard key={`rec-${job.id}`} job={job} />
            ))}
          </div>
        </div>
      )}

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
              {jobsQuery.error?.response?.data?.detail?.message ??
                "Không tải được danh sách việc làm. Hãy kiểm tra backend rồi thử lại."}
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

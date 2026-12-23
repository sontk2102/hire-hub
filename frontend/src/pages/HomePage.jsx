import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import api from "../api/client";
import { fetchJobs } from "../api/jobs";
import JobCard from "../components/JobCard";

export default function HomePage() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: async () => (await api.get("/health")).data,
  });

  const latestJobs = useQuery({
    queryKey: ["latest-jobs"],
    queryFn: () => fetchJobs({ page: 1, page_size: 4 }),
  });

  return (
    <>
      <section className="rounded-3xl bg-white p-5 shadow-sm sm:p-8">
        <h1 className="break-words text-3xl font-bold leading-tight sm:text-4xl">
          Tìm việc phù hợp, tuyển người đúng ý.
        </h1>
        <p className="mt-4 max-w-2xl text-slate-600">
          HireHub là project portfolio Fullstack: ReactJS ở frontend, FastAPI
          (Python) ở backend và PostgreSQL làm database.
        </p>
        <div className="mt-6 flex flex-col items-stretch gap-3 min-[420px]:flex-row min-[420px]:flex-wrap min-[420px]:items-center">
          <Link
            to="/jobs"
            className="rounded-lg bg-indigo-600 px-5 py-3 text-center font-medium text-white"
          >
            Xem việc làm
          </Link>
          <span className="text-sm text-slate-500">
            API:{" "}
            {health.isLoading
              ? "đang kiểm tra..."
              : health.isError
                ? "chưa kết nối được (hãy chạy backend)"
                : health.data.status}
          </span>
        </div>
      </section>

      <section className="mt-10">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-2xl font-bold">Việc làm mới nhất</h2>
          <Link to="/jobs" className="py-2 font-medium text-indigo-600">
            Xem tất cả →
          </Link>
        </div>

        <div className="mt-5">
          {latestJobs.isLoading && (
            <div className="grid gap-4 md:grid-cols-2" aria-label="Đang tải">
              {[1, 2].map((item) => (
                <div
                  key={item}
                  className="h-44 animate-pulse rounded-2xl bg-slate-200"
                />
              ))}
            </div>
          )}

          {latestJobs.isError && (
            <p className="rounded-2xl bg-white p-5 text-sm text-slate-600 shadow-sm">
              Chưa tải được việc làm mới nhất. Hãy chạy backend rồi tải lại
              trang.
            </p>
          )}

          {latestJobs.isSuccess && latestJobs.data.total === 0 && (
            <p className="rounded-2xl bg-white p-5 text-sm text-slate-600 shadow-sm">
              Chưa có tin tuyển dụng nào. Đăng nhập bằng tài khoản công ty
              demo để đăng tin đầu tiên.
            </p>
          )}

          {latestJobs.isSuccess && latestJobs.data.total > 0 && (
            <div className="grid gap-4 md:grid-cols-2">
              {latestJobs.data.items.map((job) => (
                <JobCard key={job.id} job={job} />
              ))}
            </div>
          )}
        </div>
      </section>
    </>
  );
}

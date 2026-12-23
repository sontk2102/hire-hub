import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchSavedJobs } from "../api/applications";
import JobCard, { JOB_STATUS_LABELS, formatDate } from "../components/JobCard";

const PAGE_SIZE = 10;

export default function SavedJobsPage() {
  const [page, setPage] = useState(1);
  const savedQuery = useQuery({
    queryKey: ["saved-jobs", page],
    queryFn: () => fetchSavedJobs({ page, page_size: PAGE_SIZE }),
  });

  const totalPages = savedQuery.data
    ? Math.max(1, Math.ceil(savedQuery.data.total / PAGE_SIZE))
    : 1;

  // Clamp back to the last real page (hand-edited URL, or the last
  // item of a page was just deleted/withdrawn/unsaved).
  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  return (
    <section>
      <h1 className="text-3xl font-bold">Việc làm đã lưu</h1>
      <p className="mt-2 text-slate-600">
        Các vị trí bạn đã đánh dấu để xem lại và nộp hồ sơ sau.
      </p>

      <div className="mt-6">
        {savedQuery.isLoading && (
          <div className="grid gap-4 sm:grid-cols-2" aria-label="Đang tải">
            {[1, 2].map((item) => (
              <div
                key={item}
                className="h-44 animate-pulse rounded-2xl bg-slate-200"
              />
            ))}
          </div>
        )}

        {savedQuery.isError && (
          <div className="rounded-3xl bg-white p-8 text-center shadow-sm">
            <p className="text-red-600">Không tải được việc đã lưu.</p>
            <button
              onClick={() => savedQuery.refetch()}
              className="mt-4 rounded-lg bg-indigo-600 px-5 py-2.5 font-medium text-white"
            >
              Thử lại
            </button>
          </div>
        )}

        {savedQuery.isSuccess && savedQuery.data.total === 0 && (
          <div className="rounded-3xl bg-white p-8 text-center shadow-sm">
            <p className="font-medium">Bạn chưa lưu việc làm nào.</p>
            <p className="mt-1 text-sm text-slate-500">
              Bấm “Lưu việc” ở danh sách việc làm để lưu lại tại đây.
            </p>
            <Link
              to="/jobs"
              className="mt-4 inline-block rounded-lg bg-indigo-600 px-5 py-2.5 font-medium text-white"
            >
              Xem việc làm
            </Link>
          </div>
        )}

        {savedQuery.isSuccess && savedQuery.data.total > 0 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              {savedQuery.data.items.map(({ job, saved_at }) => (
                <div key={job.id}>
                  <JobCard job={job} />
                  <p className="mt-2 px-1 text-xs text-slate-500">
                    Đã lưu ngày {formatDate(saved_at)}
                    {job.status !== "published" &&
                      ` · Tin hiện ở trạng thái: ${JOB_STATUS_LABELS[job.status] ?? job.status}`}
                  </p>
                </div>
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

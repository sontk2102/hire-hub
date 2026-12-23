import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchCompanyDashboard } from "../api/applications";
import { fetchPremiumMe } from "../api/billing";
import ApplicationStatusBadge, {
  APPLICATION_STATUS_LABELS,
} from "../components/ApplicationStatus";
import { JOB_STATUS_LABELS, formatDate } from "../components/JobCard";

function StatCard({ label, value, children }) {
  return (
    <div className="rounded-2xl bg-white p-4 shadow-sm sm:p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-bold sm:text-3xl">{value}</p>
      {children}
    </div>
  );
}

export default function CompanyDashboardPage() {
  const dashboardQuery = useQuery({
    queryKey: ["company-dashboard"],
    queryFn: fetchCompanyDashboard,
  });
  const premiumQuery = useQuery({
    queryKey: ["premium-me"],
    queryFn: fetchPremiumMe,
  });

  if (dashboardQuery.isLoading) {
    return (
      <div className="space-y-3" aria-label="Đang tải">
        {[1, 2].map((item) => (
          <div
            key={item}
            className="h-32 animate-pulse rounded-2xl bg-slate-200"
          />
        ))}
      </div>
    );
  }

  if (dashboardQuery.isError) {
    return (
      <section className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
        <p className="text-red-600">Không tải được dashboard.</p>
        <button
          onClick={() => dashboardQuery.refetch()}
          className="mt-4 rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
        >
          Thử lại
        </button>
      </section>
    );
  }

  const dashboard = dashboardQuery.data;

  return (
    <section>
      <div className="flex flex-col items-stretch justify-between gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div>
          <h1 className="break-words text-2xl font-bold sm:text-3xl">Dashboard nhà tuyển dụng</h1>
          <p className="mt-2 text-slate-600">
            Tổng quan tin tuyển dụng và hồ sơ ứng viên của công ty bạn.
          </p>
        </div>
        <Link
          to="/company/jobs/new"
          className="rounded-lg bg-indigo-600 px-5 py-3 text-center font-medium text-white"
        >
          + Đăng tin mới
        </Link>
      </div>

      {premiumQuery.data && (
        <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
          <div className="flex flex-wrap justify-between gap-2">
            <p className="font-semibold">
              Gói {premiumQuery.data.plan_name ?? "Free"}
              {premiumQuery.data.is_premium && (
                <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800">
                  PREMIUM
                </span>
              )}
            </p>
            <Link to="/premium" className="text-sm font-medium text-indigo-600 hover:underline">
              Nạp tiền / nâng cấp →
            </Link>
          </div>
          <p className="mt-2 text-sm text-slate-600">
            Quota tin đang đăng: {premiumQuery.data.job_quota_used}/
            {premiumQuery.data.job_quota_limit} · Còn{" "}
            {premiumQuery.data.featured_credits_remaining} lượt ghim Nổi bật
            {premiumQuery.data.expires_at &&
              ` · Hết hạn ${new Date(premiumQuery.data.expires_at).toLocaleDateString("vi-VN")}`}
          </p>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full bg-indigo-600"
              style={{
                width: `${Math.min(100, (premiumQuery.data.job_quota_used / Math.max(1, premiumQuery.data.job_quota_limit)) * 100)}%`,
              }}
            />
          </div>
        </div>
      )}

      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Tổng tin tuyển dụng" value={dashboard.total_jobs}>
          <Link
            to="/company/jobs"
            className="mt-1 inline-block py-1.5 text-sm font-medium text-indigo-600"
          >
            Quản lý tin →
          </Link>
        </StatCard>
        <StatCard
          label="Tin đang tuyển"
          value={dashboard.jobs_by_status.published ?? 0}
        />
        <StatCard
          label="Tổng hồ sơ ứng tuyển"
          value={dashboard.total_applications}
        />
        <StatCard
          label="Hồ sơ chờ xử lý"
          value={dashboard.applications_by_status.pending ?? 0}
        />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-3xl bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-semibold">Tin theo trạng thái</h2>
          <dl className="mt-4 space-y-2 text-sm">
            {Object.entries(JOB_STATUS_LABELS).map(([status, label]) => (
              <div key={status} className="flex justify-between">
                <dt className="text-slate-600">{label}</dt>
                <dd className="font-medium">
                  {dashboard.jobs_by_status[status] ?? 0}
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="rounded-3xl bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-semibold">Hồ sơ theo trạng thái</h2>
          <dl className="mt-4 space-y-2 text-sm">
            {Object.entries(APPLICATION_STATUS_LABELS).map(
              ([status, label]) => (
                <div key={status} className="flex justify-between">
                  <dt className="text-slate-600">{label}</dt>
                  <dd className="font-medium">
                    {dashboard.applications_by_status[status] ?? 0}
                  </dd>
                </div>
              ),
            )}
          </dl>
        </div>
      </div>

      <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm sm:p-6">
        <h2 className="font-semibold">Hồ sơ ứng tuyển gần đây</h2>
        {dashboard.recent_applications.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">
            Chưa có ứng viên nào nộp hồ sơ. Hãy đăng tin tuyển dụng để bắt
            đầu nhận hồ sơ.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-slate-100">
            {dashboard.recent_applications.map((application) => (
              <li
                key={application.id}
                className="flex flex-col items-start justify-between gap-2 py-3 sm:flex-row sm:flex-wrap sm:items-center"
              >
                <div className="min-w-0">
                  <Link
                    to={`/company/applications/${application.id}`}
                    className="break-words font-medium hover:text-indigo-600"
                  >
                    {application.candidate.full_name}
                  </Link>
                  <p className="break-words text-sm text-slate-600">
                    {application.job.title} · nộp ngày{" "}
                    {formatDate(application.created_at)}
                    {application.has_cv ? " · Có CV" : " · Chưa có CV"}
                  </p>
                </div>
                <ApplicationStatusBadge status={application.status} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

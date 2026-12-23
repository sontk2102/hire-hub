import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchAdminDashboard } from "../../api/admin";
import ApplicationStatusBadge from "../../components/ApplicationStatus";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
  StatCard,
  formatAdminDate,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

export default function AdminDashboardPage() {
  const { user, hasPermission } = useAuth();
  const canView = hasPermission("dashboard.view");
  const query = useQuery({
    queryKey: ["admin-dashboard"],
    queryFn: fetchAdminDashboard,
    enabled: canView,
  });
  const data = query.data;

  return (
    <section>
      <AdminPageHeader
        title="Quản trị HireHub"
        description="Tổng quan hệ thống, người dùng, tin tuyển dụng, hồ sơ và tin nhắn."
      />
      {user?.is_super_admin && (
        <p className="mt-2 text-sm font-medium text-amber-700">
          Bạn là Super Admin — bypass mọi kiểm tra quyền.
        </p>
      )}
      {!canView && <AdminForbidden permission="dashboard.view" />}
      {canView && query.isLoading && <AdminLoading />}
      {query.isError && (
        <AdminError
          message="Không tải được dữ liệu quản trị."
          onRetry={() => query.refetch()}
        />
      )}
      {data && (
        <>
          <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard
              label="Người dùng"
              value={data.total_users}
              hint={`Ứng viên ${data.users_by_role.candidate ?? 0} · Công ty ${data.users_by_role.company ?? 0} · Admin ${data.users_by_role.admin ?? 0} · Đang khóa ${data.locked_users}`}
            />
            <StatCard
              label="Tin tuyển dụng"
              value={data.total_jobs}
              hint={`Đang đăng ${data.jobs_by_status.published ?? 0} · Nháp ${data.jobs_by_status.draft ?? 0} · Đã đóng ${data.jobs_by_status.closed ?? 0}`}
            />
            <StatCard
              label="Hồ sơ ứng tuyển"
              value={data.total_applications}
              hint={`Chờ xử lý ${data.applications_by_status.pending ?? 0} · Phỏng vấn ${data.applications_by_status.interview ?? 0} · Offer ${data.applications_by_status.offer ?? 0}`}
            />
            <StatCard
              label="Tin nhắn"
              value={data.total_messages}
              hint={`${data.total_conversations} cuộc trò chuyện · ${data.unread_messages} chưa đọc`}
            />
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            {[
              ["/admin/users", "Quản lý người dùng", "users.view"],
              ["/admin/jobs", "Quản lý tin tuyển dụng", "jobs.view"],
              ["/admin/moderation", "Hồ sơ & chat", "moderation.view"],
              ["/admin/roles", "Role & quyền", "roles.view"],
              ["/admin/admins", "Quản lý admin", "admins.view"],
              ["/admin/audit-logs", "Nhật ký quản trị", "audit.view"],
            ]
              .filter(([, , permission]) => hasPermission(permission))
              .map(([to, label]) => (
              <Link
                key={to}
                to={to}
                className="inline-flex min-h-11 items-center rounded-lg bg-indigo-50 px-4 py-2.5 text-sm font-medium text-indigo-700 hover:bg-indigo-100"
              >
                {label}
              </Link>
            ))}
          </div>

          <div className="mt-6 grid gap-4 lg:grid-cols-2">
            <div className="rounded-3xl bg-white p-5 shadow-sm">
              <h2 className="font-semibold">Người dùng mới nhất</h2>
              <ul className="mt-3 divide-y divide-slate-100">
                {data.recent_users.map((user) => (
                  <li key={user.id} className="py-2.5 text-sm">
                    <p className="break-words font-medium">
                      {user.full_name}{" "}
                      <span className="text-slate-500">({user.role})</span>
                      {!user.is_active && (
                        <span className="ml-2 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-700">
                          Đã khóa
                        </span>
                      )}
                    </p>
                    <p className="break-all text-slate-500">
                      {user.email} · {formatAdminDate(user.created_at)}
                    </p>
                  </li>
                ))}
                {data.recent_users.length === 0 && (
                  <li className="py-3 text-sm text-slate-500">
                    Chưa có người dùng.
                  </li>
                )}
              </ul>
            </div>

            <div className="rounded-3xl bg-white p-5 shadow-sm">
              <h2 className="font-semibold">Hồ sơ ứng tuyển gần đây</h2>
              <ul className="mt-3 divide-y divide-slate-100">
                {data.recent_applications.map((application) => (
                  <li
                    key={application.id}
                    className="flex items-start justify-between gap-2 py-2.5 text-sm"
                  >
                    <div className="min-w-0">
                      <p className="break-words font-medium">
                        {application.candidate_name}
                      </p>
                      <p className="break-words text-slate-500">
                        {application.job_title} · {application.company_name}
                      </p>
                    </div>
                    <ApplicationStatusBadge status={application.status} />
                  </li>
                ))}
                {data.recent_applications.length === 0 && (
                  <li className="py-3 text-sm text-slate-500">
                    Chưa có hồ sơ ứng tuyển.
                  </li>
                )}
              </ul>
            </div>

            <div className="rounded-3xl bg-white p-5 shadow-sm lg:col-span-2">
              <h2 className="font-semibold">Hành động quản trị gần đây</h2>
              <ul className="mt-3 divide-y divide-slate-100">
                {data.recent_audit_logs.map((log) => (
                  <li key={log.id} className="py-2.5 text-sm">
                    <p className="break-words">
                      <span className="font-medium">{log.action}</span>{" "}
                      <span className="text-slate-500">
                        {log.target_type} #{log.target_id} · {log.admin_email}
                      </span>
                    </p>
                    <p className="text-slate-500">
                      {formatAdminDate(log.created_at)}
                      {log.reason ? ` · ${log.reason}` : ""}
                    </p>
                  </li>
                ))}
                {data.recent_audit_logs.length === 0 && (
                  <li className="py-3 text-sm text-slate-500">
                    Chưa có hành động quản trị nào.
                  </li>
                )}
              </ul>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

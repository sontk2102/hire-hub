import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { fetchAdminUsers, setAdminUserActive } from "../../api/admin";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
  AdminPagination,
  ConfirmActionDialog,
  formatAdminDate,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

const PAGE_SIZE = 20;
const ROLE_LABELS = {
  candidate: "Ứng viên",
  company: "Công ty",
  admin: "Admin",
};

export default function AdminUsersPage() {
  const { user: currentAdmin, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [confirmTarget, setConfirmTarget] = useState(null);

  const canView = hasPermission("users.view");
  const usersQuery = useQuery({
    enabled: canView,
    queryKey: ["admin-users", search, role, activeFilter, page],
    queryFn: () =>
      fetchAdminUsers({
        search,
        role,
        is_active: activeFilter === "" ? undefined : activeFilter === "true",
        page,
        page_size: PAGE_SIZE,
      }),
  });

  const statusMutation = useMutation({
    mutationFn: ({ userId, isActive, reason }) =>
      setAdminUserActive(userId, isActive, reason),
    onSuccess: (_data, variables) => {
      setConfirmTarget(null);
      setErrorMessage("");
      setNotice(
        variables.isActive
          ? "Đã mở khóa tài khoản."
          : "Đã khóa tài khoản. Người dùng không đăng nhập/gọi API/chat được nữa.",
      );
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["admin-dashboard"] });
    },
    onError: (error) => {
      setConfirmTarget(null);
      setErrorMessage(
        error?.response?.status === 409
          ? "Không thực hiện được: không thể khóa chính mình hoặc tài khoản admin."
          : "Không cập nhật được tài khoản, hãy thử lại.",
      );
    },
  });

  const totalPages = usersQuery.data
    ? Math.max(1, Math.ceil(usersQuery.data.total / PAGE_SIZE))
    : page;
  useEffect(() => {
    // Only clamp once fresh data for this page has arrived; while
    // fetching, data is undefined and totalPages falls back to page.
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  return (
    <section>
      <AdminPageHeader
        title="Quản lý người dùng"
        description="Tìm kiếm, lọc theo vai trò/trạng thái và khóa hoặc mở khóa tài khoản."
      />

      {!canView && <AdminForbidden permission="users.view" />}
      {notice && (
        <p className="mt-5 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {notice}
        </p>
      )}
      {errorMessage && (
        <p className="mt-5 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          {errorMessage}
        </p>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <label className="text-sm font-medium">
          Tìm theo tên/email
          <input
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            placeholder="nguyen@example.com"
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          />
        </label>
        <label className="text-sm font-medium">
          Vai trò
          <select
            value={role}
            onChange={(event) => {
              setRole(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          >
            <option value="">Tất cả</option>
            <option value="candidate">Ứng viên</option>
            <option value="company">Công ty</option>
            <option value="admin">Admin</option>
          </select>
        </label>
        <label className="text-sm font-medium">
          Trạng thái
          <select
            value={activeFilter}
            onChange={(event) => {
              setActiveFilter(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          >
            <option value="">Tất cả</option>
            <option value="true">Đang hoạt động</option>
            <option value="false">Đã khóa</option>
          </select>
        </label>
      </div>

      {usersQuery.isLoading && <AdminLoading />}
      {usersQuery.isError && (
        <AdminError
          message="Không tải được danh sách người dùng."
          onRetry={() => usersQuery.refetch()}
        />
      )}
      {usersQuery.isSuccess && usersQuery.data.total === 0 && (
        <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
          Không có người dùng nào khớp bộ lọc.
        </div>
      )}
      {usersQuery.isSuccess && usersQuery.data.total > 0 && (
        <>
          <div className="mt-6 space-y-3">
            {usersQuery.data.items.map((user) => {
              const isSelf = user.id === currentAdmin?.id;
              const canLock =
                user.is_active &&
                !isSelf &&
                user.role !== "admin" &&
                hasPermission("users.lock");
              return (
                <article
                  key={user.id}
                  className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <p className="break-words font-semibold">
                        {user.full_name}
                        {isSelf && (
                          <span className="ml-2 text-sm font-normal text-slate-500">
                            (bạn)
                          </span>
                        )}
                      </p>
                      <p className="break-all text-sm text-slate-600">
                        {user.email}
                      </p>
                      <p className="mt-1 break-words text-xs text-slate-500">
                        {ROLE_LABELS[user.role] ?? user.role}
                        {user.is_super_admin ? " · Super Admin" : ""}
                        {user.company_name ? ` · ${user.company_name}` : ""}
                        {user.headline ? ` · ${user.headline}` : ""} · Tạo{" "}
                        {formatAdminDate(user.created_at)} · Hồ sơ{" "}
                        {user.applications_count} · Tin {user.jobs_count} ·
                        Tin nhắn {user.messages_count}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                        user.is_active
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-red-50 text-red-700"
                      }`}
                    >
                      {user.is_active ? "Đang hoạt động" : "Đã khóa"}
                    </span>
                  </div>
                  <div className="mt-3">
                    {user.is_active ? (
                      <button
                        type="button"
                        disabled={!canLock}
                        title={
                          isSelf
                            ? "Không thể khóa chính mình"
                            : user.role === "admin"
                              ? "Không khóa tài khoản admin từ màn quản trị"
                              : undefined
                        }
                        onClick={() => setConfirmTarget(user)}
                        className="min-h-11 w-full rounded-lg bg-red-50 px-4 py-2.5 text-sm font-medium text-red-700 disabled:opacity-50 sm:w-auto"
                      >
                        Khóa tài khoản
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={!hasPermission("users.unlock")}
                        onClick={() => setConfirmTarget(user)}
                        className="min-h-11 w-full rounded-lg bg-emerald-50 disabled:opacity-50 px-4 py-2.5 text-sm font-medium text-emerald-700 sm:w-auto"
                      >
                        Mở khóa
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          <AdminPagination
            page={page}
            totalPages={totalPages}
            onPageChange={setPage}
          />
        </>
      )}

      {confirmTarget && (
        <ConfirmActionDialog
          title={
            confirmTarget.is_active
              ? `Khóa tài khoản ${confirmTarget.email}?`
              : `Mở khóa tài khoản ${confirmTarget.email}?`
          }
          description={
            confirmTarget.is_active
              ? "Người dùng sẽ không đăng nhập, gọi API hay chat được nữa. Dữ liệu của họ vẫn được giữ nguyên."
              : "Người dùng sẽ đăng nhập và sử dụng lại bình thường."
          }
          confirmLabel={confirmTarget.is_active ? "Khóa tài khoản" : "Mở khóa"}
          danger={confirmTarget.is_active}
          pending={statusMutation.isPending}
          onCancel={() => setConfirmTarget(null)}
          onConfirm={(reason) =>
            statusMutation.mutate({
              userId: confirmTarget.id,
              isActive: !confirmTarget.is_active,
              reason,
            })
          }
        />
      )}
    </section>
  );
}

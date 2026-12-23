import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  createAdminAccount,
  fetchAdminAccounts,
  fetchAdminRoles,
  setAdminAccountRoles,
  transferSuperAdmin,
} from "../../api/admin";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
  SuperAdminBadge,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

function errorText(error, fallback) {
  return error?.response?.data?.detail || fallback;
}

function RoleCheckboxes({ roles, selected, onToggle }) {
  if (!roles?.length) {
    return <p className="text-sm text-slate-500">Chưa có role nào.</p>;
  }
  return (
    <div className="grid gap-1 sm:grid-cols-2">
      {roles.map((role) => (
        <label
          key={role.id}
          className="flex min-h-11 cursor-pointer items-start gap-2 rounded-lg px-2 py-2 text-sm hover:bg-slate-50"
        >
          <input
            type="checkbox"
            checked={selected.includes(role.id)}
            onChange={() => onToggle(role.id)}
            className="mt-1 h-4 w-4 shrink-0"
          />
          <span className="min-w-0">
            <span className="font-medium">{role.name}</span>{" "}
            <code className="text-xs text-slate-500">{role.slug}</code>
            <span className="block text-xs text-slate-500">
              {role.permission_codes.length} quyền
            </span>
          </span>
        </label>
      ))}
    </div>
  );
}

export default function AdminAdminsPage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const canView = hasPermission("admins.view");
  const canCreate = hasPermission("admins.create");
  const canAssign =
    hasPermission("admins.update_roles") || hasPermission("roles.assign");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    email: "",
    full_name: "",
    password: "",
    role_ids: [],
  });
  const [editingId, setEditingId] = useState(null);
  const [selectedRoles, setSelectedRoles] = useState([]);
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const adminsQuery = useQuery({
    queryKey: ["admin-accounts"],
    queryFn: fetchAdminAccounts,
    enabled: canView,
  });
  const rolesQuery = useQuery({
    queryKey: ["admin-roles"],
    queryFn: fetchAdminRoles,
    enabled: canView && (canCreate || canAssign),
  });

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ["admin-accounts"] });
    queryClient.invalidateQueries({ queryKey: ["admin-roles"] });
  }

  const createMutation = useMutation({
    mutationFn: () => createAdminAccount(form),
    onSuccess: () => {
      setShowCreate(false);
      setForm({ email: "", full_name: "", password: "", role_ids: [] });
      setErrorMessage("");
      setNotice("Đã tạo admin phụ. Hãy gửi mật khẩu tạm cho họ qua kênh riêng.");
      invalidate();
    },
    onError: (error) =>
      setErrorMessage(errorText(error, "Không tạo được admin, hãy thử lại.")),
  });

  const assignMutation = useMutation({
    mutationFn: ({ userId, roleIds }) => setAdminAccountRoles(userId, roleIds),
    onSuccess: () => {
      setEditingId(null);
      setErrorMessage("");
      setNotice("Đã cập nhật role. Quyền mới có hiệu lực ngay.");
      invalidate();
    },
    onError: (error) =>
      setErrorMessage(errorText(error, "Không gán được role.")),
  });

  const transferMutation = useMutation({
    mutationFn: (userId) => transferSuperAdmin(userId),
    onSuccess: () => {
      setErrorMessage("");
      setNotice(
        "Đã chuyển Super Admin. Tải lại trang để cập nhật quyền của bạn.",
      );
      invalidate();
    },
    onError: (error) =>
      setErrorMessage(errorText(error, "Không chuyển được Super Admin.")),
  });

  function toggle(list, setList, id) {
    setList(
      list.includes(id) ? list.filter((item) => item !== id) : [...list, id],
    );
  }

  if (!canView) {
    return (
      <section>
        <AdminPageHeader
          title="Quản lý admin"
          description="Danh sách admin, role được gán và Super Admin."
        />
        <AdminForbidden permission="admins.view" />
      </section>
    );
  }

  return (
    <section>
      <AdminPageHeader
        title="Quản lý admin"
        description="Một admin có thể có nhiều role. Chỉ một Super Admin duy nhất được bypass mọi kiểm tra quyền."
      />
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

      {canCreate && !showCreate && (
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="mt-6 min-h-11 w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white sm:w-auto"
        >
          + Tạo admin phụ
        </button>
      )}

      {showCreate && (
        <form
          className="mt-6 rounded-3xl bg-white p-4 shadow-sm sm:p-6"
          onSubmit={(event) => {
            event.preventDefault();
            createMutation.mutate();
          }}
        >
          <h2 className="font-semibold">Tạo admin phụ</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium">
              Email
              <input
                type="email"
                required
                value={form.email}
                onChange={(event) =>
                  setForm({ ...form, email: event.target.value })
                }
                className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5"
              />
            </label>
            <label className="text-sm font-medium">
              Họ tên
              <input
                required
                maxLength={255}
                value={form.full_name}
                onChange={(event) =>
                  setForm({ ...form, full_name: event.target.value })
                }
                className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5"
              />
            </label>
            <label className="text-sm font-medium sm:col-span-2">
              Mật khẩu tạm (tối thiểu 12 ký tự)
              <input
                type="password"
                required
                minLength={12}
                maxLength={128}
                autoComplete="new-password"
                value={form.password}
                onChange={(event) =>
                  setForm({ ...form, password: event.target.value })
                }
                className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5"
              />
            </label>
          </div>
          <fieldset className="mt-4">
            <legend className="text-sm font-medium">
              Role ban đầu (chọn nhiều)
            </legend>
            <div className="mt-2">
              <RoleCheckboxes
                roles={rolesQuery.data}
                selected={form.role_ids}
                onToggle={(id) =>
                  toggle(form.role_ids, (role_ids) =>
                    setForm({ ...form, role_ids }),
                  id)
                }
              />
            </div>
          </fieldset>
          <div className="mt-5 flex flex-col gap-2 min-[420px]:flex-row min-[420px]:justify-end">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="min-h-11 rounded-lg border border-slate-300 px-4 py-2.5 font-medium"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="min-h-11 rounded-lg bg-indigo-600 px-4 py-2.5 font-medium text-white disabled:opacity-60"
            >
              {createMutation.isPending ? "Đang tạo…" : "Tạo admin"}
            </button>
          </div>
        </form>
      )}

      {adminsQuery.isLoading && <AdminLoading />}
      {adminsQuery.isError && (
        <AdminError
          message="Không tải được danh sách admin."
          onRetry={() => adminsQuery.refetch()}
        />
      )}
      {adminsQuery.isSuccess && (
        <div className="mt-6 space-y-3">
          {adminsQuery.data.map((admin) => {
            const isSelf = admin.id === user?.id;
            const editing = editingId === admin.id;
            return (
              <article
                key={admin.id}
                className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="break-words font-semibold">
                      {admin.full_name}
                      {isSelf && (
                        <span className="ml-2 text-sm font-normal text-slate-500">
                          (bạn)
                        </span>
                      )}
                      {admin.is_super_admin && <SuperAdminBadge />}
                    </p>
                    <p className="break-all text-sm text-slate-600">
                      {admin.email}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {admin.roles.map((role) => (
                        <span
                          key={role.id}
                          className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700"
                        >
                          {role.name} ({role.slug})
                        </span>
                      ))}
                      {!admin.is_super_admin && admin.roles.length === 0 && (
                        <span className="text-xs text-slate-500">
                          Chưa được gán role — không có quyền quản trị
                        </span>
                      )}
                    </div>
                    <p className="mt-2 break-words text-xs text-slate-500">
                      {admin.is_super_admin
                        ? "Bypass mọi kiểm tra quyền, không cần role."
                        : `${admin.permissions.length} quyền hiệu lực: ${admin.permissions.join(", ") || "không có"}`}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                      admin.is_active
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-red-50 text-red-700"
                    }`}
                  >
                    {admin.is_active ? "Đang hoạt động" : "Đã khóa"}
                  </span>
                </div>

                {!admin.is_super_admin && canAssign && !editing && (
                  <button
                    type="button"
                    disabled={isSelf && !user?.is_super_admin}
                    title={
                      isSelf && !user?.is_super_admin
                        ? "Không tự đổi role của chính mình"
                        : undefined
                    }
                    onClick={() => {
                      setEditingId(admin.id);
                      setSelectedRoles(admin.roles.map((role) => role.id));
                    }}
                    className="mt-3 min-h-11 w-full rounded-lg bg-indigo-50 px-4 py-2.5 text-sm font-medium text-indigo-700 disabled:opacity-50 sm:w-auto"
                  >
                    Gán role
                  </button>
                )}

                {editing && (
                  <div className="mt-4 rounded-2xl border border-slate-200 p-3">
                    <p className="text-sm font-medium">
                      Chọn role cho {admin.email}
                    </p>
                    <div className="mt-2">
                      <RoleCheckboxes
                        roles={rolesQuery.data}
                        selected={selectedRoles}
                        onToggle={(id) =>
                          toggle(selectedRoles, setSelectedRoles, id)
                        }
                      />
                    </div>
                    <div className="mt-3 flex flex-col gap-2 min-[420px]:flex-row min-[420px]:justify-end">
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="min-h-11 rounded-lg border border-slate-300 px-4 py-2.5 font-medium"
                      >
                        Hủy
                      </button>
                      <button
                        type="button"
                        disabled={assignMutation.isPending}
                        onClick={() =>
                          assignMutation.mutate({
                            userId: admin.id,
                            roleIds: selectedRoles,
                          })
                        }
                        className="min-h-11 rounded-lg bg-indigo-600 px-4 py-2.5 font-medium text-white disabled:opacity-60"
                      >
                        {assignMutation.isPending
                          ? "Đang lưu…"
                          : "Lưu role"}
                      </button>
                    </div>
                  </div>
                )}

                {user?.is_super_admin &&
                  !admin.is_super_admin &&
                  admin.is_active && (
                    <button
                      type="button"
                      disabled={transferMutation.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            `Chuyển Super Admin cho ${admin.email}? Bạn sẽ mất quyền bypass và chỉ còn quyền theo role được gán.`,
                          )
                        ) {
                          transferMutation.mutate(admin.id);
                        }
                      }}
                      className="mt-3 min-h-11 w-full rounded-lg bg-amber-50 px-4 py-2.5 text-sm font-medium text-amber-800 disabled:opacity-50 sm:ml-2 sm:w-auto"
                    >
                      Chuyển Super Admin cho người này
                    </button>
                  )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

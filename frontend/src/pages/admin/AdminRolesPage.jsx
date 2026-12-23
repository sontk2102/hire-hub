import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import {
  createAdminRole,
  deleteAdminRole,
  fetchAdminPermissions,
  fetchAdminRoles,
  updateAdminRole,
} from "../../api/admin";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

const GROUP_LABELS = {
  dashboard: "Tổng quan",
  users: "Người dùng",
  jobs: "Tin tuyển dụng",
  moderation: "Kiểm duyệt",
  audit: "Nhật ký",
  roles: "Role",
  admins: "Admin",
};

function errorText(error, fallback) {
  return error?.response?.data?.detail || fallback;
}

export default function AdminRolesPage() {
  const { user, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const canView = hasPermission("roles.view");
  const [editing, setEditing] = useState(null); // role or "new"
  const [form, setForm] = useState({
    slug: "",
    name: "",
    description: "",
    permission_codes: [],
  });
  const [notice, setNotice] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  const rolesQuery = useQuery({
    queryKey: ["admin-roles"],
    queryFn: fetchAdminRoles,
    enabled: canView,
  });
  const permissionsQuery = useQuery({
    queryKey: ["admin-permissions"],
    queryFn: fetchAdminPermissions,
    enabled: canView,
  });

  const grouped = useMemo(() => {
    const groups = {};
    for (const permission of permissionsQuery.data ?? []) {
      (groups[permission.group] ??= []).push(permission);
    }
    return groups;
  }, [permissionsQuery.data]);

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ["admin-roles"] });
    queryClient.invalidateQueries({ queryKey: ["admin-accounts"] });
  }

  const saveMutation = useMutation({
    mutationFn: () =>
      editing === "new"
        ? createAdminRole(form)
        : updateAdminRole(editing.id, {
            name: form.name,
            description: form.description,
            permission_codes: form.permission_codes,
          }),
    onSuccess: () => {
      setEditing(null);
      setErrorMessage("");
      setNotice("Đã lưu role. Quyền mới có hiệu lực ngay.");
      invalidate();
    },
    onError: (error) =>
      setErrorMessage(errorText(error, "Không lưu được role, hãy thử lại.")),
  });

  const deleteMutation = useMutation({
    mutationFn: (roleId) => deleteAdminRole(roleId),
    onSuccess: () => {
      setErrorMessage("");
      setNotice("Đã xóa role.");
      invalidate();
    },
    onError: (error) =>
      setErrorMessage(errorText(error, "Không xóa được role.")),
  });

  function startCreate() {
    setForm({ slug: "", name: "", description: "", permission_codes: [] });
    setEditing("new");
  }

  function startEdit(role) {
    setForm({
      slug: role.slug,
      name: role.name,
      description: role.description ?? "",
      permission_codes: role.permission_codes,
    });
    setEditing(role);
  }

  function togglePermission(code) {
    setForm((current) => ({
      ...current,
      permission_codes: current.permission_codes.includes(code)
        ? current.permission_codes.filter((item) => item !== code)
        : [...current.permission_codes, code],
    }));
  }

  if (!canView) {
    return (
      <section>
        <AdminPageHeader
          title="Role & quyền"
          description="Một role có nhiều quyền; một admin có nhiều role."
        />
        <AdminForbidden permission="roles.view" />
      </section>
    );
  }

  return (
    <section>
      <AdminPageHeader
        title="Role & quyền"
        description="Một role có nhiều quyền, một admin có nhiều role. Super Admin bypass mọi kiểm tra quyền và không cần role."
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

      {hasPermission("roles.create") && editing === null && (
        <button
          type="button"
          onClick={startCreate}
          className="mt-6 min-h-11 w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white sm:w-auto"
        >
          + Tạo role mới
        </button>
      )}

      {editing !== null && (
        <form
          className="mt-6 rounded-3xl bg-white p-4 shadow-sm sm:p-6"
          onSubmit={(event) => {
            event.preventDefault();
            saveMutation.mutate();
          }}
        >
          <h2 className="font-semibold">
            {editing === "new" ? "Tạo role" : `Sửa role ${editing.slug}`}
          </h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-medium">
              Slug
              <input
                value={form.slug}
                disabled={editing !== "new"}
                required
                pattern="[a-z][a-z0-9_-]{1,63}"
                title="Chữ thường, số, '-' hoặc '_', bắt đầu bằng chữ cái"
                onChange={(event) =>
                  setForm({ ...form, slug: event.target.value })
                }
                placeholder="vd: content_moderator"
                className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5 disabled:bg-slate-100"
              />
            </label>
            <label className="text-sm font-medium">
              Tên hiển thị
              <input
                value={form.name}
                required
                maxLength={255}
                onChange={(event) =>
                  setForm({ ...form, name: event.target.value })
                }
                className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5"
              />
            </label>
          </div>
          <label className="mt-3 block text-sm font-medium">
            Mô tả
            <textarea
              value={form.description}
              rows={2}
              maxLength={2000}
              onChange={(event) =>
                setForm({ ...form, description: event.target.value })
              }
              className="mt-1 w-full resize-none rounded-lg border border-slate-300 px-3 py-2.5"
            />
          </label>

          <fieldset className="mt-4">
            <legend className="text-sm font-medium">
              Quyền ({form.permission_codes.length} đã chọn)
            </legend>
            <div className="mt-2 grid gap-4 md:grid-cols-2">
              {Object.entries(grouped).map(([group, permissions]) => (
                <div
                  key={group}
                  className="rounded-2xl border border-slate-200 p-3"
                >
                  <p className="text-sm font-semibold">
                    {GROUP_LABELS[group] ?? group}
                  </p>
                  <div className="mt-2 space-y-1">
                    {permissions.map((permission) => (
                      <label
                        key={permission.code}
                        className="flex min-h-11 cursor-pointer items-start gap-2 rounded-lg px-2 py-2 text-sm hover:bg-slate-50"
                      >
                        <input
                          type="checkbox"
                          checked={form.permission_codes.includes(
                            permission.code,
                          )}
                          onChange={() => togglePermission(permission.code)}
                          className="mt-1 h-4 w-4 shrink-0"
                        />
                        <span className="min-w-0">
                          <span className="font-medium">{permission.name}</span>{" "}
                          <code className="break-all text-xs text-slate-500">
                            {permission.code}
                          </code>
                          {permission.description && (
                            <span className="block text-xs text-slate-500">
                              {permission.description}
                            </span>
                          )}
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </fieldset>

          <div className="mt-5 flex flex-col gap-2 min-[420px]:flex-row min-[420px]:justify-end">
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="min-h-11 rounded-lg border border-slate-300 px-4 py-2.5 font-medium"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={saveMutation.isPending}
              className="min-h-11 rounded-lg bg-indigo-600 px-4 py-2.5 font-medium text-white disabled:opacity-60"
            >
              {saveMutation.isPending ? "Đang lưu…" : "Lưu role"}
            </button>
          </div>
        </form>
      )}

      {(rolesQuery.isLoading || permissionsQuery.isLoading) && (
        <AdminLoading />
      )}
      {rolesQuery.isError && (
        <AdminError
          message="Không tải được danh sách role."
          onRetry={() => rolesQuery.refetch()}
        />
      )}
      {rolesQuery.isSuccess && (
        <div className="mt-6 space-y-3">
          {rolesQuery.data.map((role) => {
            const canEdit =
              hasPermission("roles.update") &&
              (!role.is_system || user?.is_super_admin);
            const canDelete =
              hasPermission("roles.delete") && !role.is_system;
            return (
              <article
                key={role.id}
                className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="break-words font-semibold">
                      {role.name}{" "}
                      <code className="text-xs font-normal text-slate-500">
                        {role.slug}
                      </code>
                      {role.is_system && (
                        <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                          Role hệ thống
                        </span>
                      )}
                    </p>
                    {role.description && (
                      <p className="mt-1 break-words text-sm text-slate-600">
                        {role.description}
                      </p>
                    )}
                    <p className="mt-1 text-xs text-slate-500">
                      {role.permission_codes.length} quyền ·{" "}
                      {role.users_count} admin đang dùng
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {role.permission_codes.map((code) => (
                        <code
                          key={code}
                          className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] text-indigo-700"
                        >
                          {code}
                        </code>
                      ))}
                      {role.permission_codes.length === 0 && (
                        <span className="text-xs text-slate-500">
                          Chưa có quyền nào
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <div className="mt-3 flex flex-col gap-2 min-[420px]:flex-row">
                  <button
                    type="button"
                    disabled={!canEdit}
                    title={
                      role.is_system && !user?.is_super_admin
                        ? "Chỉ Super Admin sửa được role hệ thống"
                        : undefined
                    }
                    onClick={() => startEdit(role)}
                    className="min-h-11 rounded-lg bg-indigo-50 px-4 py-2.5 text-sm font-medium text-indigo-700 disabled:opacity-50"
                  >
                    Sửa
                  </button>
                  <button
                    type="button"
                    disabled={!canDelete || deleteMutation.isPending}
                    title={
                      role.is_system
                        ? "Không xóa được role hệ thống"
                        : role.users_count > 0
                          ? "Role đang được gán, hãy gỡ gán trước"
                          : undefined
                    }
                    onClick={() => {
                      if (
                        window.confirm(
                          `Xóa role "${role.name}" (${role.slug})?`,
                        )
                      ) {
                        deleteMutation.mutate(role.id);
                      }
                    }}
                    className="min-h-11 rounded-lg bg-red-50 px-4 py-2.5 text-sm font-medium text-red-700 disabled:opacity-50"
                  >
                    Xóa
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

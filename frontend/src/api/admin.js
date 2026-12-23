import api from "./client";

function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(
      ([, value]) => value !== undefined && value !== null && value !== "",
    ),
  );
}

export async function fetchAdminDashboard() {
  const { data } = await api.get("/admin/dashboard");
  return data;
}

export async function fetchAdminUsers(params = {}) {
  const { data } = await api.get("/admin/users", {
    params: cleanParams(params),
  });
  return data;
}

export async function setAdminUserActive(userId, isActive, reason) {
  const { data } = await api.patch(`/admin/users/${userId}/status`, {
    is_active: isActive,
    reason: reason || null,
  });
  return data;
}

export async function fetchAdminJobs(params = {}) {
  const { data } = await api.get("/admin/jobs", {
    params: cleanParams(params),
  });
  return data;
}

export async function setAdminJobStatus(jobId, status, reason) {
  const { data } = await api.patch(`/admin/jobs/${jobId}/status`, {
    status,
    reason: reason || null,
  });
  return data;
}

export async function fetchAdminApplications(params = {}) {
  const { data } = await api.get("/admin/applications", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchAdminConversations(params = {}) {
  const { data } = await api.get("/admin/conversations", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchAdminConversationMessages(
  conversationId,
  reason,
  params = {},
) {
  // POST body: the moderation reason must not land in URLs/logs.
  const { data } = await api.post(
    `/admin/conversations/${conversationId}/messages`,
    { reason, ...params },
  );
  return data;
}

export async function fetchAdminAuditLogs(params = {}) {
  const { data } = await api.get("/admin/audit-logs", {
    params: cleanParams(params),
  });
  return data;
}


export async function fetchAdminPermissions() {
  const { data } = await api.get("/admin/permissions");
  return data;
}

export async function fetchAdminRoles() {
  const { data } = await api.get("/admin/roles");
  return data;
}

export async function createAdminRole(payload) {
  const { data } = await api.post("/admin/roles", payload);
  return data;
}

export async function updateAdminRole(roleId, payload) {
  const { data } = await api.patch(`/admin/roles/${roleId}`, payload);
  return data;
}

export async function deleteAdminRole(roleId) {
  await api.delete(`/admin/roles/${roleId}`);
}

export async function fetchAdminAccounts() {
  const { data } = await api.get("/admin/admins");
  return data;
}

export async function createAdminAccount(payload) {
  const { data } = await api.post("/admin/admins", payload);
  return data;
}

export async function setAdminAccountRoles(userId, roleIds) {
  const { data } = await api.put(`/admin/admins/${userId}/roles`, {
    role_ids: roleIds,
  });
  return data;
}

export async function transferSuperAdmin(userId) {
  const { data } = await api.post(
    `/admin/admins/${userId}/transfer-super-admin`,
  );
  return data;
}

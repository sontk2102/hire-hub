import api from "./client";

export async function fetchNotifications({ before_id, limit = 20 } = {}) {
  const params = { limit };
  if (before_id != null) params.before_id = before_id;
  const { data } = await api.get("/notifications", { params });
  return data;
}

export async function fetchNotificationUnreadCount() {
  const { data } = await api.get("/notifications/unread-count");
  return data;
}

export async function markNotificationRead(id) {
  const { data } = await api.post(`/notifications/${id}/read`);
  return data;
}

export async function markAllNotificationsRead() {
  const { data } = await api.post("/notifications/read-all");
  return data;
}

export async function deleteNotification(id) {
  await api.delete(`/notifications/${id}`);
}

export async function fetchNotificationWsTicket() {
  const { data } = await api.post("/notifications/ws-ticket");
  return data;
}

export function notificationSocketUrl() {
  const apiBase = import.meta.env.VITE_API_URL ?? "/api";
  if (/^https?:\/\//.test(apiBase)) {
    const url = new URL(apiBase);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = `${url.pathname.replace(/\/$/, "")}/ws/notifications`;
    return url.toString();
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${apiBase.replace(/\/$/, "")}/ws/notifications`;
}

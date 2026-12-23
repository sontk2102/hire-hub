import api from "./client";

export async function openConversation(applicationId) {
  const { data } = await api.post(
    `/applications/${applicationId}/conversation`,
  );
  return data;
}

export async function fetchConversations(params = {}) {
  const { data } = await api.get("/conversations", { params });
  return data;
}

export async function fetchConversation(conversationId) {
  const { data } = await api.get(`/conversations/${conversationId}`);
  return data;
}

export async function fetchMessages(conversationId, params = {}) {
  const { data } = await api.get(
    `/conversations/${conversationId}/messages`,
    { params },
  );
  return data;
}

export async function sendMessageRest(conversationId, body, clientMessageId) {
  const { data } = await api.post(
    `/conversations/${conversationId}/messages`,
    { body, client_message_id: clientMessageId },
  );
  return data;
}

export async function markConversationRead(conversationId, upToMessageId) {
  const { data } = await api.post(`/conversations/${conversationId}/read`, {
    up_to_message_id: upToMessageId ?? null,
  });
  return data;
}

export async function fetchUnreadCount() {
  const { data } = await api.get("/conversations/unread-count");
  return data;
}

export async function fetchWsTicket(conversationId) {
  const { data } = await api.post(
    `/conversations/${conversationId}/ws-ticket`,
  );
  return data;
}

export function conversationSocketUrl(conversationId) {
  const apiBase = import.meta.env.VITE_API_URL ?? "/api";
  if (/^https?:\/\//.test(apiBase)) {
    const url = new URL(apiBase);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = `${url.pathname.replace(/\/$/, "")}/ws/conversations/${conversationId}`;
    return url.toString();
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}${apiBase.replace(/\/$/, "")}/ws/conversations/${conversationId}`;
}

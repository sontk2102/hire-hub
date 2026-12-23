import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  conversationSocketUrl,
  fetchConversation,
  fetchConversations,
  fetchMessages,
  fetchWsTicket,
  markConversationRead,
  sendMessageRest,
} from "../api/chat";
import ApplicationStatusBadge from "../components/ApplicationStatus";
import { useAuth } from "../features/auth/AuthContext";

function formatTime(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
  }).format(new Date(value));
}

function mergeMessages(current, incoming) {
  const byId = new Map();
  const byClientId = new Map();
  for (const message of current) {
    if (message.id) byId.set(message.id, message);
    if (message.client_message_id) {
      byClientId.set(message.client_message_id, message);
    }
  }
  let next = [...current];
  for (const message of incoming) {
    if (message.id && byId.has(message.id)) {
      next = next.map((item) =>
        item.id === message.id ? { ...item, ...message } : item,
      );
    } else if (
      message.client_message_id &&
      byClientId.has(message.client_message_id)
    ) {
      next = next.map((item) =>
        item.client_message_id === message.client_message_id
          ? { ...message, local_status: undefined }
          : item,
      );
    } else {
      next.push(message);
    }
  }
  return next.sort((a, b) => {
    if (a.id && b.id) return a.id - b.id;
    return new Date(a.created_at) - new Date(b.created_at);
  });
}

function ChatThread({ conversationId, autoRead = true }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [messages, setMessages] = useState([]);
  const [hasMore, setHasMore] = useState(false);
  const [nextBeforeId, setNextBeforeId] = useState(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [draft, setDraft] = useState("");
  const [connection, setConnection] = useState("connecting");
  const [otherOnline, setOtherOnline] = useState(false);
  const [otherTyping, setOtherTyping] = useState(false);
  const [canSend, setCanSend] = useState(true);
  const [appStatus, setAppStatus] = useState(null);
  const [deleted, setDeleted] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const socketRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const pingTimerRef = useRef(null);
  const typingTimerRef = useRef(null);
  const typingSentRef = useRef(false);
  const scrollRef = useRef(null);
  const nearBottomRef = useRef(true);
  const lastMessageIdRef = useRef(0);
  const closedRef = useRef(false);
  const messagesRef = useRef([]);
  const autoReadRef = useRef(autoRead);
  autoReadRef.current = autoRead;
  const otherTypingTimerRef = useRef(null);
  const lastTypingSentAtRef = useRef(0);

  const conversationQuery = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => fetchConversation(conversationId),
  });
  const conversation = conversationQuery.data;

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    if (conversation) {
      setCanSend(conversation.can_send);
      setAppStatus(conversation.application_status);
    }
  }, [conversation]);

  const scrollToBottom = useCallback((smooth = false) => {
    const element = scrollRef.current;
    if (element) {
      element.scrollTo({
        top: element.scrollHeight,
        behavior: smooth ? "smooth" : "auto",
      });
    }
  }, []);

  const invalidateLists = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ["conversations"] });
    queryClient.invalidateQueries({ queryKey: ["unread-count"] });
  }, [queryClient]);

  const markRead = useCallback(
    async (upToMessageId) => {
      // Never mark read for a thread hidden on mobile (list view)
      // or a background tab the user is not looking at.
      if (!autoReadRef.current || document.visibilityState !== "visible") {
        return;
      }
      try {
        if (socketRef.current?.readyState === WebSocket.OPEN) {
          socketRef.current.send(
            JSON.stringify({
              type: "mark_read",
              up_to_message_id: upToMessageId ?? null,
            }),
          );
          // Lists refresh on the server read_ack, not optimistically.
        } else {
          await markConversationRead(conversationId, upToMessageId);
          invalidateLists();
        }
      } catch {
        // Read receipts are best-effort; history refetch reconciles.
      }
    },
    [conversationId, invalidateLists],
  );

  // Initial history load.
  useEffect(() => {
    let cancelled = false;
    setMessages([]);
    setDeleted(false);
    fetchMessages(conversationId, { limit: 50 })
      .then((data) => {
        if (cancelled) return;
        // Merge, not overwrite: WS events may have arrived first.
        setMessages((current) => mergeMessages(current, data.items));
        setHasMore(data.has_more);
        setNextBeforeId(data.next_before_id);
        lastMessageIdRef.current = Math.max(
          lastMessageIdRef.current,
          data.items.at(-1)?.id ?? 0,
        );
        requestAnimationFrame(() => scrollToBottom(false));
        markRead(data.items.at(-1)?.id);
      })
      .catch(() => {
        if (!cancelled) {
          setErrorMessage("Không tải được lịch sử tin nhắn.");
        }
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  // WebSocket lifecycle with ticket auth + exponential reconnect.
  useEffect(() => {
    closedRef.current = false;
    let attempt = 0;

    async function syncMissed() {
      try {
        let afterId = lastMessageIdRef.current || undefined;
        let lastSeenId = null;
        // Page through everything missed while offline (>100 too).
        for (let page = 0; page < 50; page += 1) {
          const data = await fetchMessages(conversationId, {
            after_id: afterId,
            limit: 100,
          });
          if (!data.items.length) break;
          setMessages((current) => mergeMessages(current, data.items));
          lastSeenId = data.items.at(-1).id;
          lastMessageIdRef.current = Math.max(
            lastMessageIdRef.current,
            lastSeenId,
          );
          if (!data.has_more) break;
          afterId = lastSeenId;
        }
        if (lastSeenId) {
          if (nearBottomRef.current) {
            requestAnimationFrame(() => scrollToBottom(true));
          }
          markRead(lastSeenId);
        }
        // Resend optimistic messages that never got an ack; the
        // client_message_id makes this idempotent server-side.
        for (const pending of messagesRef.current.filter(
          (item) => item.local_status === "sending",
        )) {
          socketRef.current?.send(
            JSON.stringify({
              type: "send_message",
              body: pending.body,
              client_message_id: pending.client_message_id,
            }),
          );
        }
      } catch {
        // Next reconnect tries again.
      }
    }

    async function connect() {
      if (closedRef.current) return;
      setConnection(attempt === 0 ? "connecting" : "reconnecting");
      let ticket;
      try {
        ticket = (await fetchWsTicket(conversationId)).ticket;
      } catch (error) {
        const status = error?.response?.status;
        if (status === 403 || status === 404) {
          // Deleted conversation / not a participant / locked:
          // retrying forever would never succeed.
          setConnection("offline");
          setErrorMessage(
            "Cuộc trò chuyện không còn khả dụng hoặc bạn không có quyền truy cập.",
          );
          return;
        }
        scheduleReconnect();
        return;
      }
      if (closedRef.current) return;
      const socket = new WebSocket(conversationSocketUrl(conversationId));
      socketRef.current = socket;

      socket.onopen = () => {
        socket.send(JSON.stringify({ type: "auth", ticket }));
      };
      socket.onmessage = (raw) => {
        let event;
        try {
          event = JSON.parse(raw.data);
        } catch {
          return;
        }
        if (event.type === "ready") {
          attempt = 0;
          setConnection("online");
          setOtherOnline(Boolean(event.other_online));
          setCanSend(Boolean(event.can_send));
          setAppStatus(event.application_status);
          pingTimerRef.current = window.setInterval(() => {
            if (socket.readyState === WebSocket.OPEN) {
              socket.send(JSON.stringify({ type: "ping" }));
            }
          }, 25000);
          syncMissed();
        } else if (event.type === "message_created") {
          const message = event.message;
          lastMessageIdRef.current = Math.max(
            lastMessageIdRef.current,
            message.id,
          );
          setMessages((current) => mergeMessages(current, [message]));
          if (message.sender_id !== user.id) {
            markRead(message.id);
          }
          invalidateLists();
          if (nearBottomRef.current || message.sender_id === user.id) {
            requestAnimationFrame(() => scrollToBottom(true));
          }
        } else if (event.type === "message_ack") {
          setMessages((current) =>
            mergeMessages(current, [event.message]),
          );
        } else if (event.type === "read_ack") {
          invalidateLists();
        } else if (event.type === "message_read") {
          setMessages((current) =>
            current.map((message) =>
              message.sender_id === user.id &&
              message.id &&
              message.id <= event.up_to_message_id &&
              !message.read_at
                ? { ...message, read_at: event.read_at }
                : message,
            ),
          );
        } else if (event.type === "typing") {
          setOtherTyping(Boolean(event.is_typing));
          window.clearTimeout(otherTypingTimerRef.current);
          if (event.is_typing) {
            otherTypingTimerRef.current = window.setTimeout(
              () => setOtherTyping(false),
              3500,
            );
          }
        } else if (event.type === "presence") {
          setOtherOnline(Boolean(event.online));
        } else if (event.type === "application_status") {
          setAppStatus(event.application_status);
          setCanSend(Boolean(event.can_send));
          queryClient.invalidateQueries({
            queryKey: ["conversation", conversationId],
          });
        } else if (event.type === "conversation_deleted") {
          closedRef.current = true;
          setDeleted(true);
          setCanSend(false);
          invalidateLists();
        } else if (event.type === "error") {
          if (event.client_message_id) {
            setMessages((current) =>
              current.map((message) =>
                message.client_message_id === event.client_message_id
                  ? { ...message, local_status: "failed" }
                  : message,
              ),
            );
          }
          setErrorMessage(
            event.code === "rate_limited"
              ? `Bạn gửi quá nhanh, thử lại sau ${event.retry_after ?? "ít"} giây.`
              : "Không gửi được tin nhắn, hãy thử lại.",
          );
        }
      };
      socket.onclose = (closeEvent) => {
        window.clearInterval(pingTimerRef.current);
        if (socketRef.current === socket) socketRef.current = null;
        if ([4403, 4429].includes(closeEvent.code)) {
          // Locked/promoted account or too many sockets: stop.
          closedRef.current = true;
          setConnection("offline");
          setOtherOnline(false);
          return;
        }
        if (!closedRef.current) {
          setConnection("reconnecting");
          setOtherOnline(false);
          scheduleReconnect();
        }
      };
      socket.onerror = () => socket.close();
    }

    function scheduleReconnect() {
      if (closedRef.current) return;
      attempt += 1;
      const delay = Math.min(15000, 1000 * 2 ** Math.min(attempt, 4));
      reconnectTimerRef.current = window.setTimeout(connect, delay);
    }

    connect();
    return () => {
      closedRef.current = true;
      window.clearTimeout(reconnectTimerRef.current);
      window.clearInterval(pingTimerRef.current);
      socketRef.current?.close();
      socketRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId, user.id]);

  async function loadOlder() {
    if (!nextBeforeId || loadingOlder) return;
    setLoadingOlder(true);
    const element = scrollRef.current;
    const previousHeight = element?.scrollHeight ?? 0;
    try {
      const data = await fetchMessages(conversationId, {
        before_id: nextBeforeId,
        limit: 50,
      });
      setMessages((current) => mergeMessages(current, data.items));
      setHasMore(data.has_more);
      setNextBeforeId(data.next_before_id);
      requestAnimationFrame(() => {
        if (element) {
          element.scrollTop = element.scrollHeight - previousHeight;
        }
      });
    } catch {
      setErrorMessage("Không tải được tin nhắn cũ hơn.");
    } finally {
      setLoadingOlder(false);
    }
  }

  function sendTyping(isTyping) {
    const socket = socketRef.current;
    if (socket?.readyState !== WebSocket.OPEN) return;
    const now = Date.now();
    if (
      isTyping &&
      typingSentRef.current &&
      now - lastTypingSentAtRef.current < 1500
    ) {
      return;
    }
    typingSentRef.current = isTyping;
    lastTypingSentAtRef.current = now;
    socket.send(JSON.stringify({ type: "typing", is_typing: isTyping }));
  }

  function handleDraftChange(value) {
    setDraft(value);
    sendTyping(value.trim().length > 0);
    window.clearTimeout(typingTimerRef.current);
    typingTimerRef.current = window.setTimeout(
      () => sendTyping(false),
      2000,
    );
  }

  async function deliver(message) {
    const socket = socketRef.current;
    if (
      !message.forceRest &&
      socket?.readyState === WebSocket.OPEN &&
      connection === "online"
    ) {
      socket.send(
        JSON.stringify({
          type: "send_message",
          body: message.body,
          client_message_id: message.client_message_id,
        }),
      );
      window.setTimeout(() => {
        const stillPending = messagesRef.current.some(
          (item) =>
            item.client_message_id === message.client_message_id &&
            item.local_status === "sending",
        );
        if (stillPending) {
          // No ack in 10s: retry over REST with the same
          // client_message_id (idempotent if the WS send landed).
          deliver({ ...message, forceRest: true });
        }
      }, 10000);
      return;
    }
    // REST fallback while the socket is reconnecting.
    try {
      const saved = await sendMessageRest(
        conversationId,
        message.body,
        message.client_message_id,
      );
      lastMessageIdRef.current = Math.max(
        lastMessageIdRef.current,
        saved.id,
      );
      setMessages((current) => mergeMessages(current, [saved]));
      invalidateLists();
    } catch (error) {
      setMessages((current) =>
        current.map((item) =>
          item.client_message_id === message.client_message_id
            ? { ...item, local_status: "failed" }
            : item,
        ),
      );
      setErrorMessage(
        error?.response?.status === 409
          ? "Hồ sơ đã kết thúc nên cuộc trò chuyện chỉ còn xem lại."
          : error?.response?.status === 429
            ? "Bạn gửi quá nhanh, hãy chờ một chút rồi thử lại."
            : "Không gửi được tin nhắn, hãy thử lại.",
      );
    }
  }

  function handleSend() {
    const body = draft.trim();
    if (!body || !canSend || deleted) return;
    const message = {
      id: null,
      conversation_id: Number(conversationId),
      sender_id: user.id,
      body,
      client_message_id:
        window.crypto?.randomUUID?.() ??
        `local-${Date.now()}-${Math.random()}`,
      read_at: null,
      created_at: new Date().toISOString(),
      local_status: "sending",
    };
    setMessages((current) => mergeMessages(current, [message]));
    setDraft("");
    sendTyping(false);
    setErrorMessage("");
    nearBottomRef.current = true;
    requestAnimationFrame(() => scrollToBottom(true));
    deliver(message);
  }

  const lastOwnMessage = useMemo(
    () =>
      [...messages].reverse().find((message) => message.sender_id === user.id),
    [messages, user.id],
  );

  if (conversationQuery.isLoading) {
    return <div className="h-96 animate-pulse rounded-3xl bg-slate-200" />;
  }
  if (conversationQuery.isError || !conversation) {
    return (
      <div className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
        <p className="font-medium">
          Không tìm thấy cuộc trò chuyện, hoặc bạn không phải người tham gia.
        </p>
        <Link
          to="/messages"
          className="mt-4 inline-block rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
        >
          ← Danh sách tin nhắn
        </Link>
      </div>
    );
  }

  const other = conversation.other_participant;
  const connectionLabel = {
    online: otherOnline ? "Đang hoạt động" : "Không trực tuyến",
    connecting: "Đang kết nối…",
    reconnecting: "Mất kết nối, đang kết nối lại…",
  }[connection];

  return (
    <div className="flex min-h-[70vh] flex-col overflow-hidden rounded-3xl bg-white shadow-sm">
      <div className="border-b border-slate-100 px-4 py-3 sm:px-5">
        <div className="flex items-start gap-3">
          <Link
            to="/messages"
            className="inline-flex min-h-11 shrink-0 items-center rounded-lg border border-slate-300 px-3 text-sm font-medium md:hidden"
          >
            ← Quay lại
          </Link>
          <div className="min-w-0 flex-1">
            <p className="break-words font-semibold">
              {other.company_name ?? other.full_name}
            </p>
            <p className="break-words text-sm text-slate-600">
              {conversation.job_title} · {conversation.company_name}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              <span
                className={`mr-1 inline-block h-2 w-2 rounded-full ${
                  connection === "online" && otherOnline
                    ? "bg-emerald-500"
                    : "bg-slate-300"
                }`}
                aria-hidden="true"
              />
              {connectionLabel}
              {otherTyping ? " · Đang nhập…" : ""}
            </p>
          </div>
          <ApplicationStatusBadge status={appStatus ?? conversation.application_status} />
        </div>
      </div>

      <div
        ref={scrollRef}
        onScroll={(event) => {
          const element = event.currentTarget;
          nearBottomRef.current =
            element.scrollHeight - element.scrollTop - element.clientHeight <
            120;
        }}
        className="flex-1 space-y-3 overflow-y-auto bg-slate-50 px-4 py-4 sm:px-5"
        aria-live="polite"
      >
        {hasMore && (
          <div className="text-center">
            <button
              type="button"
              disabled={loadingOlder}
              onClick={loadOlder}
              className="min-h-11 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium disabled:opacity-60"
            >
              {loadingOlder ? "Đang tải…" : "Xem tin nhắn cũ hơn"}
            </button>
          </div>
        )}
        {messages.length === 0 && (
          <p className="py-10 text-center text-sm text-slate-500">
            Chưa có tin nhắn nào. Hãy gửi lời chào đầu tiên nhé!
          </p>
        )}
        {messages.map((message) => {
          const mine = message.sender_id === user.id;
          const isLastOwn =
            lastOwnMessage &&
            message.client_message_id === lastOwnMessage.client_message_id &&
            message.id === lastOwnMessage.id;
          return (
            <div
              key={message.id ?? message.client_message_id}
              className={`flex ${mine ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 shadow-sm sm:max-w-[70%] ${
                  mine
                    ? "rounded-br-md bg-indigo-600 text-white"
                    : "rounded-bl-md bg-white text-slate-900"
                }`}
              >
                {/* Plain text node only: message HTML is never rendered. */}
                <p className="whitespace-pre-line break-words text-[15px]">
                  {message.body}
                </p>
                <p
                  className={`mt-1 text-right text-[11px] ${
                    mine ? "text-indigo-100" : "text-slate-400"
                  }`}
                >
                  {formatTime(message.created_at)}
                  {mine && message.local_status === "sending"
                    ? " · Đang gửi…"
                    : mine && message.local_status === "failed"
                      ? " · Gửi thất bại"
                      : mine && isLastOwn && message.read_at
                        ? " · Đã đọc"
                        : mine && isLastOwn
                          ? " · Đã gửi"
                          : ""}
                </p>
                {mine && message.local_status === "failed" && (
                  <button
                    type="button"
                    onClick={() => {
                      setMessages((current) =>
                        current.map((item) =>
                          item.client_message_id ===
                          message.client_message_id
                            ? { ...item, local_status: "sending" }
                            : item,
                        ),
                      );
                      deliver(message);
                    }}
                    className="mt-1 min-h-9 rounded-lg bg-white/20 px-3 py-1.5 text-xs font-medium"
                  >
                    Gửi lại
                  </button>
                )}
              </div>
            </div>
          );
        })}
        {otherTyping && (
          <p className="text-sm italic text-slate-500">Đang nhập…</p>
        )}
      </div>

      {errorMessage && (
        <p className="bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {errorMessage}
        </p>
      )}
      {deleted ? (
        <p className="bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Hồ sơ đã được rút nên cuộc trò chuyện đã đóng.
        </p>
      ) : !canSend ? (
        <p className="bg-slate-100 px-4 py-3 text-sm text-slate-600">
          Hồ sơ đã kết thúc (offer/từ chối) nên cuộc trò chuyện chỉ còn
          xem lại lịch sử.
        </p>
      ) : (
        <div className="flex items-end gap-2 border-t border-slate-100 px-3 py-3 sm:px-4">
          <label className="sr-only" htmlFor="chat-draft">
            Nội dung tin nhắn
          </label>
          <textarea
            id="chat-draft"
            value={draft}
            rows={2}
            maxLength={2000}
            placeholder="Nhập tin nhắn… (Enter gửi, Shift+Enter xuống dòng)"
            onChange={(event) => handleDraftChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                handleSend();
              }
            }}
            className="min-h-11 min-w-0 flex-1 resize-none rounded-xl border border-slate-300 px-3 py-2.5"
          />
          <button
            type="button"
            disabled={!draft.trim()}
            onClick={handleSend}
            className="min-h-11 shrink-0 rounded-xl bg-indigo-600 px-4 py-2.5 font-medium text-white disabled:opacity-50"
          >
            Gửi
          </button>
        </div>
      )}
    </div>
  );
}

export default function MessagesPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [listPage, setListPage] = useState(1);
  const [isDesktop, setIsDesktop] = useState(
    () => window.matchMedia("(min-width: 768px)").matches,
  );
  useEffect(() => {
    const media = window.matchMedia("(min-width: 768px)");
    const onChange = (event) => setIsDesktop(event.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);
  const conversationsQuery = useQuery({
    queryKey: ["conversations", search, listPage],
    queryFn: () =>
      fetchConversations({ search, page: listPage, page_size: 50 }),
    refetchInterval: 30000,
    placeholderData: (previous) => previous,
  });
  const conversations = conversationsQuery.data?.items ?? [];
  const totalConversations = conversationsQuery.data?.total ?? 0;
  const selectedId =
    conversationId ?? (conversations[0] ? String(conversations[0].id) : null);

  return (
    <section>
      <h1 className="text-2xl font-bold sm:text-3xl">Tin nhắn</h1>
      <p className="mt-2 text-slate-600">
        Trò chuyện trực tiếp với nhà tuyển dụng/ứng viên theo từng hồ sơ
        ứng tuyển.
      </p>

      <div className="mt-6 grid gap-4 md:grid-cols-[320px_minmax(0,1fr)]">
        <div
          className={`${conversationId ? "hidden md:block" : "block"} overflow-hidden rounded-3xl bg-white shadow-sm`}
        >
          {conversationsQuery.isLoading && (
            <div className="space-y-3 p-4" aria-label="Đang tải">
              {[1, 2, 3].map((item) => (
                <div
                  key={item}
                  className="h-20 animate-pulse rounded-2xl bg-slate-200"
                />
              ))}
            </div>
          )}
          {conversationsQuery.isError && (
            <div className="p-5 text-center">
              <p className="text-red-600">Không tải được tin nhắn.</p>
              <button
                onClick={() => conversationsQuery.refetch()}
                className="mt-3 min-h-11 rounded-lg bg-indigo-600 px-4 py-2.5 font-medium text-white"
              >
                Thử lại
              </button>
            </div>
          )}
          {conversationsQuery.isSuccess && conversations.length === 0 && (
            <div className="p-5 text-center text-sm text-slate-600">
              <p className="font-medium text-slate-900">
                Chưa có cuộc trò chuyện nào.
              </p>
              <p className="mt-1">
                Khi bạn nộp hồ sơ (hoặc nhận hồ sơ ứng tuyển), bấm
                “Nhắn tin” ở hồ sơ đó để bắt đầu.
              </p>
            </div>
          )}
          <div className="border-b border-slate-100 p-3">
            <label className="sr-only" htmlFor="conversation-search">
              Tìm cuộc trò chuyện
            </label>
            <input
              id="conversation-search"
              value={search}
              maxLength={200}
              placeholder="Tìm theo tin, công ty, ứng viên…"
              onChange={(event) => {
                setSearch(event.target.value);
                setListPage(1);
              }}
              className="min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5"
            />
          </div>
          <ul className="divide-y divide-slate-100">
            {conversations.map((conversation) => {
              const other = conversation.other_participant;
              const active = String(conversation.id) === selectedId;
              return (
                <li key={conversation.id}>
                  <button
                    type="button"
                    onClick={() =>
                      navigate(`/messages/${conversation.id}`)
                    }
                    className={`block min-h-11 w-full px-4 py-3.5 text-left hover:bg-indigo-50 ${
                      active ? "bg-indigo-50" : ""
                    }`}
                  >
                    <span className="flex items-start justify-between gap-2">
                      <span className="min-w-0 break-words font-semibold">
                        {other.company_name ?? other.full_name}
                      </span>
                      {conversation.unread_count > 0 && (
                        <span className="shrink-0 rounded-full bg-red-500 px-2 py-0.5 text-xs font-bold text-white">
                          {conversation.unread_count > 99
                            ? "99+"
                            : conversation.unread_count}
                        </span>
                      )}
                    </span>
                    <span className="mt-0.5 block break-words text-sm text-slate-600">
                      {conversation.job_title}
                    </span>
                    <span className="mt-0.5 block truncate text-sm text-slate-500">
                      {conversation.last_message
                        ? conversation.last_message.body
                        : "Chưa có tin nhắn"}
                    </span>
                    <span className="mt-0.5 block text-xs text-slate-400">
                      {formatTime(
                        conversation.last_message_at ??
                          conversation.created_at,
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          {totalConversations > 50 && (
            <div className="flex items-center justify-between border-t border-slate-100 p-3 text-sm">
              <button
                type="button"
                disabled={listPage <= 1}
                onClick={() => setListPage((page) => page - 1)}
                className="min-h-11 rounded-lg border border-slate-300 px-3 py-2 disabled:opacity-50"
              >
                Trang trước
              </button>
              <span>
                Trang {listPage}/
                {Math.ceil(totalConversations / 50)}
              </span>
              <button
                type="button"
                disabled={listPage >= Math.ceil(totalConversations / 50)}
                onClick={() => setListPage((page) => page + 1)}
                className="min-h-11 rounded-lg border border-slate-300 px-3 py-2 disabled:opacity-50"
              >
                Trang sau
              </button>
            </div>
          )}
        </div>

        <div className={conversationId ? "block" : "hidden md:block"}>
          {selectedId ? (
            <ChatThread
              key={selectedId}
              conversationId={selectedId}
              autoRead={Boolean(conversationId) || isDesktop}
            />
          ) : (
            <div className="flex min-h-[70vh] items-center justify-center rounded-3xl bg-white p-8 text-center text-slate-500 shadow-sm">
              Chọn một cuộc trò chuyện để xem tin nhắn.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

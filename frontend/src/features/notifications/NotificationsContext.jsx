import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  deleteNotification,
  fetchNotificationUnreadCount,
  fetchNotificationWsTicket,
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  notificationSocketUrl,
} from "../../api/notifications";
import { useAuth } from "../auth/AuthContext";

const NotificationsContext = createContext(null);

export const NOTIFICATIONS_PAGE_SIZE = 20;
const PING_INTERVAL_MS = 25000;
// No message (pong included) for this long means a half-dead socket:
// close it so the reconnect path takes over.
const SOCKET_SILENCE_LIMIT_MS = 70000;
const POLL_INTERVAL_MS = 30000;
const MAX_RECONNECT_DELAY_MS = 30000;

function mergeNotification(existing, incoming) {
  if (!existing) return incoming;
  const existingTime = Date.parse(existing.updated_at ?? "") || 0;
  const incomingTime = Date.parse(incoming.updated_at ?? "") || 0;
  const winner = incomingTime >= existingTime ? incoming : existing;
  // read_at never goes back to null server-side; a stale list response
  // must not resurrect an item the user just marked read.
  if (existing.read_at && !winner.read_at) {
    return { ...winner, read_at: existing.read_at };
  }
  return winner;
}

function extractNotification(event) {
  if (event.notification?.id != null) return event.notification;
  if (event.item?.id != null) return event.item;
  if (event.id != null && (event.title || event.type !== "unread_count")) {
    return event;
  }
  return null;
}

export function NotificationsProvider({ children }) {
  const { user } = useAuth();
  const userId = user?.id ?? null;

  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [nextBeforeId, setNextBeforeId] = useState(null);
  const [initialLoading, setInitialLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [listError, setListError] = useState(false);
  const [connected, setConnected] = useState(false);

  const itemsRef = useRef([]);
  const unreadRef = useRef(0);
  const nextBeforeIdRef = useRef(null);
  const connectedRef = useRef(false);
  // Bumped whenever the session (user) changes so in-flight requests
  // from the previous account can never write into the next one.
  const sessionRef = useRef(0);
  const deletedIdsRef = useRef(new Set());
  const refreshInFlightRef = useRef(null);
  const loadMoreInFlightRef = useRef(false);
  const lastFocusRefreshRef = useRef(0);

  const applyItems = useCallback((next) => {
    itemsRef.current = next;
    setItems(next);
  }, []);

  const applyUnread = useCallback((value) => {
    const next = Math.max(0, Math.floor(Number(value) || 0));
    unreadRef.current = next;
    setUnreadCount(next);
  }, []);

  const applyNextBeforeId = useCallback((value) => {
    nextBeforeIdRef.current = value ?? null;
    setNextBeforeId(value ?? null);
  }, []);

  const mergeItems = useCallback(
    (incoming) => {
      const byId = new Map(itemsRef.current.map((item) => [item.id, item]));
      for (const item of incoming) {
        if (item?.id == null || deletedIdsRef.current.has(item.id)) continue;
        byId.set(item.id, mergeNotification(byId.get(item.id), item));
      }
      const next = [...byId.values()].sort((a, b) => b.id - a.id);
      applyItems(next);
      return next;
    },
    [applyItems],
  );

  const refreshUnread = useCallback(async () => {
    if (!userId) return;
    const session = sessionRef.current;
    try {
      const data = await fetchNotificationUnreadCount();
      if (session !== sessionRef.current) return;
      if (data?.unread_count != null) applyUnread(data.unread_count);
    } catch {
      // Badge keeps its last known value; polling/WS will retry.
    }
  }, [userId, applyUnread]);

  // Fetch the newest page and merge it into whatever is already
  // loaded (older pages from "load more" survive a refresh). The
  // pagination cursor only moves on loadMore, except for the very
  // first load where it is seeded here.
  const refresh = useCallback(() => {
    if (!userId) return Promise.resolve();
    if (refreshInFlightRef.current) return refreshInFlightRef.current;
    const session = sessionRef.current;
    const isFirstLoad = itemsRef.current.length === 0;
    if (isFirstLoad) setInitialLoading(true);
    const promise = (async () => {
      try {
        const data = await fetchNotifications({
          limit: NOTIFICATIONS_PAGE_SIZE,
        });
        if (session !== sessionRef.current) return;
        const pageItems = data.items ?? [];
        const knownIds = new Set(itemsRef.current.map((item) => item.id));
        mergeItems(pageItems);
        if (data.unread_count != null) applyUnread(data.unread_count);
        if (isFirstLoad) {
          applyNextBeforeId(data.next_before_id ?? null);
        } else if (
          nextBeforeIdRef.current == null &&
          data.next_before_id != null &&
          pageItems.length > 0 &&
          !pageItems.some((item) => knownIds.has(item.id))
        ) {
          // Everything was loaded before, but a burst of new items
          // while offline may have opened a gap between this page
          // and the previously loaded ones: re-arm load-more so the
          // gap can be paged through (merge dedupes the overlap).
          applyNextBeforeId(data.next_before_id);
        }
        setListError(false);
      } catch {
        if (session !== sessionRef.current) return;
        setListError(true);
        // The badge can still work even if the list endpoint fails.
        refreshUnread();
      } finally {
        if (session === sessionRef.current) setInitialLoading(false);
        if (refreshInFlightRef.current === promise) {
          refreshInFlightRef.current = null;
        }
      }
    })();
    refreshInFlightRef.current = promise;
    return promise;
  }, [userId, mergeItems, applyUnread, applyNextBeforeId, refreshUnread]);

  const loadMore = useCallback(async () => {
    if (!userId || loadMoreInFlightRef.current) return;
    const beforeId = nextBeforeIdRef.current;
    if (beforeId == null) return;
    const session = sessionRef.current;
    loadMoreInFlightRef.current = true;
    setLoadingMore(true);
    try {
      const data = await fetchNotifications({
        before_id: beforeId,
        limit: NOTIFICATIONS_PAGE_SIZE,
      });
      if (session !== sessionRef.current) return;
      mergeItems(data.items ?? []);
      if (data.unread_count != null) applyUnread(data.unread_count);
      applyNextBeforeId(data.next_before_id ?? null);
      setListError(false);
    } catch (error) {
      if (session === sessionRef.current) setListError(true);
      throw error;
    } finally {
      loadMoreInFlightRef.current = false;
      if (session === sessionRef.current) setLoadingMore(false);
    }
  }, [userId, mergeItems, applyUnread, applyNextBeforeId]);

  const markRead = useCallback(
    async (id) => {
      const existing = itemsRef.current.find((item) => item.id === id);
      if (!existing || existing.read_at) return;
      const session = sessionRef.current;
      applyItems(
        itemsRef.current.map((item) =>
          item.id === id
            ? { ...item, read_at: new Date().toISOString() }
            : item,
        ),
      );
      applyUnread(unreadRef.current - 1);
      try {
        const updated = await markNotificationRead(id);
        if (session !== sessionRef.current) return;
        if (updated?.id != null) mergeItems([updated]);
      } catch (error) {
        if (session === sessionRef.current) {
          applyItems(
            itemsRef.current.map((item) =>
              item.id === id ? existing : item,
            ),
          );
          applyUnread(unreadRef.current + 1);
        }
        throw error;
      }
    },
    [applyItems, applyUnread, mergeItems],
  );

  const markAllRead = useCallback(async () => {
    if (unreadRef.current === 0) return;
    const session = sessionRef.current;
    const now = new Date().toISOString();
    applyItems(
      itemsRef.current.map((item) =>
        item.read_at ? item : { ...item, read_at: now },
      ),
    );
    applyUnread(0);
    try {
      const data = await markAllNotificationsRead();
      if (session !== sessionRef.current) return;
      applyUnread(data?.unread_count ?? 0);
    } catch (error) {
      if (session === sessionRef.current) refresh();
      throw error;
    }
  }, [applyItems, applyUnread, refresh]);

  const remove = useCallback(
    async (id) => {
      const existing = itemsRef.current.find((item) => item.id === id);
      if (!existing) return;
      const session = sessionRef.current;
      deletedIdsRef.current.add(id);
      applyItems(itemsRef.current.filter((item) => item.id !== id));
      if (!existing.read_at) applyUnread(unreadRef.current - 1);
      try {
        await deleteNotification(id);
      } catch (error) {
        deletedIdsRef.current.delete(id);
        if (session === sessionRef.current) {
          mergeItems([existing]);
          if (!existing.read_at) applyUnread(unreadRef.current + 1);
        }
        throw error;
      }
    },
    [applyItems, applyUnread, mergeItems],
  );

  // Session lifecycle: initial load, WebSocket with ticket auth +
  // exponential-backoff reconnect (fresh ticket every attempt),
  // 30s unread polling while the socket is down, and refetch on
  // focus / tab becoming visible again. Cleanup on logout or user
  // switch closes the socket, stops timers and wipes state.
  useEffect(() => {
    sessionRef.current += 1;
    const session = sessionRef.current;
    deletedIdsRef.current = new Set();
    refreshInFlightRef.current = null;
    loadMoreInFlightRef.current = false;
    applyItems([]);
    applyUnread(0);
    applyNextBeforeId(null);
    setListError(false);
    setLoadingMore(false);
    connectedRef.current = false;
    setConnected(false);

    if (!userId) {
      setInitialLoading(false);
      return undefined;
    }

    let closed = false;
    let attempt = 0;
    let socket = null;
    let reconnectTimer = null;
    let pingTimer = null;
    let lastMessageAt = 0;

    const isCurrent = () => !closed && session === sessionRef.current;

    function handleEvent(event) {
      if (event.type === "notification_created") {
        const notification = extractNotification(event);
        if (notification) {
          const isNew = !itemsRef.current.some(
            (item) => item.id === notification.id,
          );
          mergeItems([notification]);
          if (event.unread_count == null && isNew && !notification.read_at) {
            applyUnread(unreadRef.current + 1);
          }
        } else {
          // Event without a notification payload: resync the list.
          refresh();
        }
      } else if (event.type === "notification_updated") {
        const notification = extractNotification(event);
        if (notification) {
          const existing = itemsRef.current.find(
            (item) => item.id === notification.id,
          );
          if (existing) {
            mergeItems([notification]);
            if (event.unread_count == null) {
              const wasUnread = !existing.read_at;
              const isUnread = !notification.read_at;
              if (wasUnread !== isUnread) {
                applyUnread(unreadRef.current + (isUnread ? 1 : -1));
              }
            }
          } else if (event.unread_count == null) {
            // Outside the loaded range: only the badge can change.
            refreshUnread();
          }
        } else {
          refresh();
        }
      } else if (event.type === "notification_deleted") {
        const deletedId = event.notification_id ?? event.id;
        if (deletedId != null) {
          const existing = itemsRef.current.find(
            (item) => item.id === deletedId,
          );
          if (existing) {
            deletedIdsRef.current.add(deletedId);
            applyItems(
              itemsRef.current.filter((item) => item.id !== deletedId),
            );
            if (event.unread_count == null && !existing.read_at) {
              applyUnread(unreadRef.current - 1);
            }
          }
        }
      }
      // Absolute counts from the server always win over local deltas.
      if (event.unread_count != null) applyUnread(event.unread_count);
    }

    function scheduleReconnect() {
      if (!isCurrent() || reconnectTimer) return;
      attempt += 1;
      const backoff = Math.min(
        MAX_RECONNECT_DELAY_MS,
        1000 * 2 ** Math.min(attempt, 5),
      );
      const delay = backoff + Math.random() * 500;
      reconnectTimer = window.setTimeout(() => {
        reconnectTimer = null;
        connect();
      }, delay);
    }

    async function connect() {
      if (!isCurrent()) return;
      if (
        socket &&
        (socket.readyState === WebSocket.OPEN ||
          socket.readyState === WebSocket.CONNECTING)
      ) {
        return;
      }
      let ticket;
      try {
        // Tickets are one-time: every (re)connect fetches a fresh one.
        ticket = (await fetchNotificationWsTicket()).ticket;
      } catch {
        // Includes "backend not deployed yet" 404s: keep retrying
        // with backoff while polling covers the badge. A 401 is
        // handled by the axios interceptor (logout + redirect),
        // which tears this effect down.
        scheduleReconnect();
        return;
      }
      if (!isCurrent()) return;

      socket = new WebSocket(notificationSocketUrl());
      const currentSocket = socket;

      currentSocket.onopen = () => {
        lastMessageAt = Date.now();
        currentSocket.send(JSON.stringify({ type: "auth", ticket }));
      };
      currentSocket.onmessage = (raw) => {
        lastMessageAt = Date.now();
        let event;
        try {
          event = JSON.parse(raw.data);
        } catch {
          return;
        }
        if (!isCurrent()) return;
        if (event.type === "ready") {
          attempt = 0;
          connectedRef.current = true;
          setConnected(true);
          if (event.unread_count != null) applyUnread(event.unread_count);
          window.clearInterval(pingTimer);
          pingTimer = window.setInterval(() => {
            if (currentSocket.readyState !== WebSocket.OPEN) return;
            if (Date.now() - lastMessageAt > SOCKET_SILENCE_LIMIT_MS) {
              currentSocket.close();
              return;
            }
            currentSocket.send(JSON.stringify({ type: "ping" }));
          }, PING_INTERVAL_MS);
          // Sync anything missed while disconnected (also covers the
          // first connect if the initial REST load raced/failed).
          refresh();
        } else if (event.type === "pong") {
          // lastMessageAt above is the watchdog feed.
        } else {
          handleEvent(event);
        }
      };
      currentSocket.onclose = () => {
        window.clearInterval(pingTimer);
        pingTimer = null;
        if (socket === currentSocket) socket = null;
        if (!isCurrent()) return;
        connectedRef.current = false;
        setConnected(false);
        scheduleReconnect();
      };
      currentSocket.onerror = () => currentSocket.close();
    }

    function refreshOnReturn() {
      if (document.visibilityState === "hidden") return;
      const now = Date.now();
      // focus + visibilitychange usually fire together.
      if (now - lastFocusRefreshRef.current < 5000) return;
      lastFocusRefreshRef.current = now;
      refresh();
    }

    function handleOnline() {
      if (!isCurrent() || connectedRef.current) return;
      window.clearTimeout(reconnectTimer);
      reconnectTimer = null;
      attempt = 0;
      connect();
    }

    refresh();
    connect();

    // Light fallback while the socket is down: badge only. The list
    // itself refetches when the dropdown/page opens or WS returns.
    const pollTimer = window.setInterval(() => {
      if (isCurrent() && !connectedRef.current) refreshUnread();
    }, POLL_INTERVAL_MS);

    window.addEventListener("focus", refreshOnReturn);
    window.addEventListener("online", handleOnline);
    document.addEventListener("visibilitychange", refreshOnReturn);

    return () => {
      closed = true;
      sessionRef.current += 1;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(pingTimer);
      window.clearInterval(pollTimer);
      window.removeEventListener("focus", refreshOnReturn);
      window.removeEventListener("online", handleOnline);
      document.removeEventListener("visibilitychange", refreshOnReturn);
      if (socket) {
        socket.onclose = null;
        socket.close();
        socket = null;
      }
      connectedRef.current = false;
    };
    // refresh/refreshUnread are stable per userId; the session guard
    // above is what actually scopes this effect.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId]);

  const value = {
    items,
    unreadCount,
    hasMore: nextBeforeId != null,
    initialLoading,
    loadingMore,
    listError,
    connected,
    refresh,
    loadMore,
    markRead,
    markAllRead,
    remove,
  };

  return (
    <NotificationsContext.Provider value={value}>
      {children}
    </NotificationsContext.Provider>
  );
}

export function useNotifications() {
  const context = useContext(NotificationsContext);
  if (!context) {
    throw new Error(
      "useNotifications must be used within NotificationsProvider",
    );
  }
  return context;
}

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { fetchUnreadCount } from "../api/chat";
import NotificationBell from "../components/NotificationBell";
import { useAuth } from "../features/auth/AuthContext";
import { NotificationsProvider } from "../features/notifications/NotificationsContext";

export default function MainLayout() {
  const { user, logout, hasPermission } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const isChatParticipant =
    user?.role === "candidate" || user?.role === "company";
  const unreadQuery = useQuery({
    queryKey: ["unread-count"],
    queryFn: fetchUnreadCount,
    enabled: isChatParticipant,
    refetchInterval: 30000,
  });
  const unreadCount = unreadQuery.data?.unread_count ?? 0;

  // Close the mobile menu whenever the route changes.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  function handleLogout() {
    setMenuOpen(false);
    logout();
    navigate("/");
  }

  const adminLinks = [
    { to: "/admin", label: "Quản trị", permission: "dashboard.view" },
    { to: "/admin/users", label: "Người dùng", permission: "users.view" },
    { to: "/admin/jobs", label: "Tin tuyển dụng", permission: "jobs.view" },
    {
      to: "/admin/moderation",
      label: "Hồ sơ & chat",
      permission: "moderation.view",
    },
    { to: "/admin/roles", label: "Role & quyền", permission: "roles.view" },
    { to: "/admin/admins", label: "Admin", permission: "admins.view" },
    { to: "/admin/billing", label: "Thanh toán", permission: "billing.view" },
    { to: "/admin/audit-logs", label: "Nhật ký", permission: "audit.view" },
  ].filter((link) => hasPermission(link.permission));
  // An admin with no permissions still gets the /admin entry so
  // they see the "not granted yet" notice instead of a dead end.
  if (user?.role === "admin" && adminLinks.length === 0) {
    adminLinks.push({ to: "/admin", label: "Quản trị" });
  }

  const roleLinks =
    user?.role === "admin"
      ? adminLinks
      : user?.role === "company"
        ? [
            { to: "/company/dashboard", label: "Dashboard" },
            { to: "/company/jobs", label: "Tin của tôi" },
            { to: "/premium", label: "Premium" },
            { to: "/wallet", label: "Ví" },
            { to: "/messages", label: "Tin nhắn", badge: unreadCount },
          ]
        : user?.role === "candidate"
          ? [
              { to: "/candidate/applications", label: "Hồ sơ ứng tuyển" },
              { to: "/candidate/saved-jobs", label: "Việc đã lưu" },
              { to: "/premium", label: "Premium" },
              { to: "/wallet", label: "Ví" },
              { to: "/messages", label: "Tin nhắn", badge: unreadCount },
            ]
          : [];

  const navLinks = [
    ...(user?.role === "admin" ? [] : [{ to: "/jobs", label: "Việc làm" }]),
    ...roleLinks,
    ...(user && user.role !== "admin"
      ? [{ to: "/profile", label: "Hồ sơ" }]
      : []),
  ];

  return (
    <NotificationsProvider>
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b bg-white/95 backdrop-blur">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:py-4">
          <Link
            to="/"
            className="shrink-0 text-xl font-bold text-indigo-600"
            aria-label="HireHub - Trang chủ"
          >
            HireHub
          </Link>

          <div className="flex min-w-0 items-center justify-end gap-2 sm:gap-3">
          {/* Desktop / tablet navigation */}
          <nav
            className="hidden min-w-0 items-center justify-end gap-4 text-sm font-medium md:flex lg:gap-5"
            aria-label="Điều hướng chính"
          >
            {navLinks.map((link) => (
              <Link
                key={link.to}
                to={link.to}
                className="inline-flex items-center gap-1.5 whitespace-nowrap py-2 hover:text-indigo-600"
              >
                {link.label}
                {link.badge > 0 && (
                  <span className="rounded-full bg-red-500 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                    {link.badge > 99 ? "99+" : link.badge}
                  </span>
                )}
              </Link>
            ))}
          </nav>

          {/* Notifications bell: every role, desktop + mobile. The
              "Tin nhắn" badge above stays chat-only. */}
          {user && <NotificationBell />}

          {user ? (
            <div className="hidden items-center gap-4 text-sm font-medium md:flex lg:gap-5">
              <span className="hidden max-w-44 truncate text-slate-500 lg:inline">
                {user.full_name} ({user.is_super_admin ? "super admin" : user.role})
              </span>
              <button
                onClick={handleLogout}
                className="min-h-11 shrink-0 rounded-lg bg-slate-900 px-3 py-2 text-white"
              >
                Đăng xuất
              </button>
            </div>
          ) : (
            <div className="hidden items-center gap-4 text-sm font-medium md:flex lg:gap-5">
              <Link
                to="/login"
                className="whitespace-nowrap py-2 hover:text-indigo-600"
              >
                Đăng nhập
              </Link>
              <Link
                to="/register"
                className="inline-flex min-h-11 shrink-0 items-center rounded-lg bg-indigo-600 px-3 py-2 text-white"
              >
                Đăng ký
              </Link>
            </div>
          )}

          {/* Mobile menu toggle */}
          <button
            type="button"
            className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-slate-300 text-slate-700 md:hidden"
            aria-expanded={menuOpen}
            aria-controls="mobile-navigation"
            aria-label={menuOpen ? "Đóng menu" : "Mở menu"}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span aria-hidden="true" className="text-xl leading-none">
              {menuOpen ? "✕" : "☰"}
            </span>
          </button>
          </div>
        </div>

        {/* Mobile navigation panel */}
        {menuOpen && (
          <nav
            id="mobile-navigation"
            className="border-t border-slate-100 bg-white px-4 py-3 md:hidden"
            aria-label="Điều hướng chính trên di động"
          >
            <div className="mx-auto flex w-full max-w-6xl flex-col gap-1 text-[15px] font-medium">
              {user && (
                <p className="break-words px-3 py-2 text-sm font-normal text-slate-500">
                  {user.full_name} ({user.is_super_admin ? "super admin" : user.role})
                  {user.is_premium && (
                    <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800">
                      PREMIUM
                    </span>
                  )}
                  <span className="block break-all">{user.email}</span>
                </p>
              )}
              {navLinks.map((link) => (
                <Link
                  key={link.to}
                  to={link.to}
                  className="flex items-center gap-2 rounded-lg px-3 py-3 hover:bg-indigo-50 hover:text-indigo-600"
                >
                  {link.label}
                  {link.badge > 0 && (
                    <span className="rounded-full bg-red-500 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                      {link.badge > 99 ? "99+" : link.badge}
                    </span>
                  )}
                </Link>
              ))}
              {user ? (
                <button
                  onClick={handleLogout}
                  className="mt-1 min-h-11 rounded-lg bg-slate-900 px-3 py-3 text-left text-white"
                >
                  Đăng xuất
                </button>
              ) : (
                <>
                  <Link
                    to="/login"
                    className="rounded-lg px-3 py-3 hover:bg-indigo-50 hover:text-indigo-600"
                  >
                    Đăng nhập
                  </Link>
                  <Link
                    to="/register"
                    className="mt-1 rounded-lg bg-indigo-600 px-3 py-3 text-center text-white"
                  >
                    Đăng ký
                  </Link>
                </>
              )}
            </div>
          </nav>
        )}
      </header>
      <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:py-10">
        <Outlet />
      </main>
    </div>
    </NotificationsProvider>
  );
}

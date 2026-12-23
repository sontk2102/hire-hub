import { Link, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../features/auth/AuthContext";

export default function MainLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/");
  }

  return (
    <div className="min-h-screen">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
          <Link to="/" className="text-xl font-bold text-indigo-600">
            HireHub
          </Link>
          <nav className="flex flex-wrap items-center justify-end gap-4 text-sm font-medium">
            <Link to="/jobs" className="hover:text-indigo-600">
              Việc làm
            </Link>
            {user ? (
              <>
                {user.role === "company" && (
                  <>
                    <Link
                      to="/company/dashboard"
                      className="hover:text-indigo-600"
                    >
                      Dashboard
                    </Link>
                    <Link
                      to="/company/jobs"
                      className="hover:text-indigo-600"
                    >
                      Tin của tôi
                    </Link>
                  </>
                )}
                {user.role === "candidate" && (
                  <>
                    <Link
                      to="/candidate/applications"
                      className="hover:text-indigo-600"
                    >
                      Hồ sơ ứng tuyển
                    </Link>
                    <Link
                      to="/candidate/saved-jobs"
                      className="hover:text-indigo-600"
                    >
                      Việc đã lưu
                    </Link>
                  </>
                )}
                <Link to="/profile" className="hover:text-indigo-600">
                  Hồ sơ
                </Link>
                <span className="text-slate-500">
                  {user.full_name} ({user.role})
                </span>
                <button
                  onClick={handleLogout}
                  className="rounded-lg bg-slate-900 px-3 py-2 text-white"
                >
                  Đăng xuất
                </button>
              </>
            ) : (
              <>
                <Link to="/login" className="hover:text-indigo-600">
                  Đăng nhập
                </Link>
                <Link
                  to="/register"
                  className="rounded-lg bg-indigo-600 px-3 py-2 text-white"
                >
                  Đăng ký
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-10">
        <Outlet />
      </main>
    </div>
  );
}

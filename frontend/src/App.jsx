import { Suspense, lazy } from "react";
import { Route, Routes } from "react-router-dom";
import MainLayout from "./layouts/MainLayout";
import ProtectedRoute from "./routes/ProtectedRoute";
const CandidateApplicationsPage = lazy(() => import("./pages/CandidateApplicationsPage"));
const CompanyApplicationDetailPage = lazy(() => import("./pages/CompanyApplicationDetailPage"));
const CompanyApplicantsPage = lazy(() => import("./pages/CompanyApplicantsPage"));
const CompanyDashboardPage = lazy(() => import("./pages/CompanyDashboardPage"));
const CompanyJobFormPage = lazy(() => import("./pages/CompanyJobFormPage"));
const CompanyJobsPage = lazy(() => import("./pages/CompanyJobsPage"));
const HomePage = lazy(() => import("./pages/HomePage"));
const JobDetailPage = lazy(() => import("./pages/JobDetailPage"));
const JobsPage = lazy(() => import("./pages/JobsPage"));
const LoginPage = lazy(() => import("./pages/LoginPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));
const SavedJobsPage = lazy(() => import("./pages/SavedJobsPage"));
const MessagesPage = lazy(() => import("./pages/MessagesPage"));
const NotificationsPage = lazy(() => import("./pages/NotificationsPage"));
const AdminDashboardPage = lazy(
  () => import("./pages/admin/AdminDashboardPage"),
);
const AdminUsersPage = lazy(() => import("./pages/admin/AdminUsersPage"));
const AdminJobsPage = lazy(() => import("./pages/admin/AdminJobsPage"));
const AdminModerationPage = lazy(
  () => import("./pages/admin/AdminModerationPage"),
);
const AdminAuditPage = lazy(() => import("./pages/admin/AdminAuditPage"));
const AdminRolesPage = lazy(() => import("./pages/admin/AdminRolesPage"));
const AdminAdminsPage = lazy(() => import("./pages/admin/AdminAdminsPage"));
const AdminBillingPage = lazy(() => import("./pages/admin/AdminBillingPage"));
const PremiumPage = lazy(() => import("./pages/PremiumPage"));
const WalletPage = lazy(() => import("./pages/WalletPage"));

function candidatePage(element) {
  return <ProtectedRoute role="candidate">{element}</ProtectedRoute>;
}

function companyPage(element) {
  return <ProtectedRoute role="company">{element}</ProtectedRoute>;
}

function adminPage(element) {
  return <ProtectedRoute role="admin">{element}</ProtectedRoute>;
}

export default function App() {
  return (
    <Suspense fallback={<p className="text-slate-500">Đang tải...</p>}>
    <Routes>
      <Route element={<MainLayout />}>
        <Route index element={<HomePage />} />
        <Route path="jobs" element={<JobsPage />} />
        <Route path="jobs/:id" element={<JobDetailPage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route
          path="profile"
          element={
            <ProtectedRoute role={["candidate", "company"]}>
              <ProfilePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="messages"
          element={
            <ProtectedRoute role={["candidate", "company"]}>
              <MessagesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="notifications"
          element={
            <ProtectedRoute>
              <NotificationsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="messages/:conversationId"
          element={
            <ProtectedRoute role={["candidate", "company"]}>
              <MessagesPage />
            </ProtectedRoute>
          }
        />
        <Route path="admin" element={adminPage(<AdminDashboardPage />)} />
        <Route
          path="admin/users"
          element={adminPage(<AdminUsersPage />)}
        />
        <Route path="admin/jobs" element={adminPage(<AdminJobsPage />)} />
        <Route path="admin/billing" element={adminPage(<AdminBillingPage />)} />
        <Route
          path="premium"
          element={
            <ProtectedRoute role={["candidate", "company"]}>
              <PremiumPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="wallet"
          element={
            <ProtectedRoute role={["candidate", "company"]}>
              <WalletPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="admin/moderation"
          element={adminPage(<AdminModerationPage />)}
        />
        <Route path="admin/roles" element={adminPage(<AdminRolesPage />)} />
        <Route
          path="admin/admins"
          element={adminPage(<AdminAdminsPage />)}
        />
        <Route
          path="admin/audit-logs"
          element={adminPage(<AdminAuditPage />)}
        />
        <Route
          path="candidate/applications"
          element={candidatePage(<CandidateApplicationsPage />)}
        />
        <Route
          path="candidate/saved-jobs"
          element={candidatePage(<SavedJobsPage />)}
        />
        <Route
          path="company/dashboard"
          element={companyPage(<CompanyDashboardPage />)}
        />
        <Route
          path="company/jobs"
          element={companyPage(<CompanyJobsPage />)}
        />
        <Route
          path="company/jobs/new"
          element={companyPage(<CompanyJobFormPage />)}
        />
        <Route
          path="company/jobs/:id/edit"
          element={companyPage(<CompanyJobFormPage />)}
        />
        <Route
          path="company/jobs/:id/applications"
          element={companyPage(<CompanyApplicantsPage />)}
        />
        <Route
          path="company/applications/:id"
          element={companyPage(<CompanyApplicationDetailPage />)}
        />
        <Route
          path="*"
          element={
            <section className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
              <h1 className="text-2xl font-bold">Không tìm thấy trang</h1>
              <p className="mt-2 text-slate-600">
                Đường dẫn này không tồn tại hoặc đã bị di chuyển.
              </p>
            </section>
          }
        />
      </Route>
    </Routes>
    </Suspense>
  );
}

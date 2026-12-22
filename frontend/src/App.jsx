import { Route, Routes } from "react-router-dom";
import MainLayout from "./layouts/MainLayout";
import HomePage from "./pages/HomePage";
import CompanyJobFormPage from "./pages/CompanyJobFormPage";
import CompanyJobsPage from "./pages/CompanyJobsPage";
import JobDetailPage from "./pages/JobDetailPage";
import JobsPage from "./pages/JobsPage";
import LoginPage from "./pages/LoginPage";
import ProfilePage from "./pages/ProfilePage";
import RegisterPage from "./pages/RegisterPage";
import ProtectedRoute from "./routes/ProtectedRoute";

export default function App() {
  return (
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
            <ProtectedRoute>
              <ProfilePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="company/jobs"
          element={
            <ProtectedRoute role="company">
              <CompanyJobsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="company/jobs/new"
          element={
            <ProtectedRoute role="company">
              <CompanyJobFormPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="company/jobs/:id/edit"
          element={
            <ProtectedRoute role="company">
              <CompanyJobFormPage />
            </ProtectedRoute>
          }
        />
        {/* TODO: /candidate/*, /company/dashboard */}
      </Route>
    </Routes>
  );
}

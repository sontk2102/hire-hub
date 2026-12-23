import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";
import { fetchCurrentUser, login as loginRequest } from "../../api/auth";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!localStorage.getItem("access_token")) {
      setLoading(false);
      return;
    }
    fetchCurrentUser()
      .then(setUser)
      .catch((error) => {
        // Only a real 401 kills the stored token; a network blip or
        // 500 at startup must not log the user out permanently.
        if (error?.response?.status === 401) {
          localStorage.removeItem("access_token");
        }
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    function onUnauthorized() {
      // Token expired mid-session (see api/client.js interceptor).
      queryClient.clear();
      setUser(null);
    }
    window.addEventListener("hirehub:unauthorized", onUnauthorized);
    return () =>
      window.removeEventListener("hirehub:unauthorized", onUnauthorized);
  }, [queryClient]);

  async function login(email, password) {
    // Private query keys do not include the user id, so cached data
    // from a previous account on this browser must never render for
    // the next one.
    queryClient.clear();
    const { access_token } = await loginRequest({ email, password });
    localStorage.setItem("access_token", access_token);
    const currentUser = await fetchCurrentUser();
    setUser(currentUser);
    return currentUser;
  }

  function logout() {
    localStorage.removeItem("access_token");
    queryClient.clear();
    setUser(null);
  }

  // RBAC: super admin bypasses every permission; regular admins
  // need the code in their effective permissions (from /auth/me).
  // The backend re-checks on every request regardless.
  function hasPermission(code) {
    if (!user || user.role !== "admin") return false;
    if (user.is_super_admin) return true;
    return (user.permissions ?? []).includes(code);
  }

  return (
    <AuthContext.Provider
      value={{ user, loading, login, logout, hasPermission }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}

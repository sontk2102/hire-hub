import axios from "axios";

// Local dev: Vite proxies /api -> http://localhost:8000 (see vite.config.js)
// Docker / production: set VITE_API_URL, e.g. http://localhost:8000/api
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? "/api",
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Access tokens expire after 30 minutes and there is no refresh token
// yet. A 401 from any endpoint other than login means the stored
// token is dead: drop it, tell AuthContext to clear user + query
// cache, and send the user back to login instead of leaving every
// protected page showing a generic load error with a useless retry.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const url = error?.config?.url ?? "";
    if (status === 401 && !url.includes("/auth/login")) {
      localStorage.removeItem("access_token");
      window.dispatchEvent(new Event("hirehub:unauthorized"));
      if (window.location.pathname !== "/login") {
        window.location.assign("/login");
      }
    }
    return Promise.reject(error);
  },
);

export default api;

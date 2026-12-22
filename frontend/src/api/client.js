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

export default api;

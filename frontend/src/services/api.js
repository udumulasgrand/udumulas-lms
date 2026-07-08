/**
 * Udumula's LMS — Unified API Client
 */

const BASE = "/api";

function getToken() {
  return localStorage.getItem("lms_token");
}

function emitDataChanged(path) {
  if (typeof window === "undefined") return;
  if (path?.startsWith("/auth/")) return;
  window.dispatchEvent(new CustomEvent("lms:data_changed", { detail: { path } }));
}

function isMutatingMethod(method) {
  return ["POST", "PUT", "PATCH", "DELETE"].includes(String(method || "").toUpperCase());
}

async function request(method, path, body, opts = {}) {
  const headers = { ...opts.headers };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const isForm = body instanceof FormData;
  if (body && !isForm) headers["Content-Type"] = "application/json";

  // Timeout: without one, a hung backend or a dropped lodge Wi-Fi packet
  // leaves the UI spinning forever with no error (the axios client already
  // had a 30s timeout; this fetch client had none). Blob downloads (reports,
  // ID images) get longer.
  const timeoutMs = opts.timeoutMs ?? (opts.blob ? 120_000 : 30_000);
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;

  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: isForm ? body : body ? JSON.stringify(body) : undefined,
      signal: controller?.signal,
    });
  } catch (e) {
    if (e?.name === "AbortError") {
      const err = new Error("Request timed out. Please check the connection and try again.");
      err.status = 0;
      throw err;
    }
    const err = new Error("Network error. Please check the connection and try again.");
    err.status = 0;
    throw err;
  } finally {
    if (timer) clearTimeout(timer);
  }

  if (res.status === 401) {
    localStorage.removeItem("lms_token");
    localStorage.removeItem("lms_user");
    window.location.href = "/login";
    return;
  }

  if (opts.blob) {
    if (!res.ok) throw new Error("Download failed");
    return res.blob();
  }

  let data = {};
  try { data = await res.json(); } catch {}

  if (!res.ok) {
    const msg = data?.detail || data?.message || `Error ${res.status}`;
    const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    err.status = res.status;
    err.data = data;
    throw err;
  }

  if (isMutatingMethod(method)) emitDataChanged(path);
  return data;
}


export async function openProtectedFile(filePath) {
  if (!filePath) return;
  // Safari (iPad/iPhone/Mac) blocks window.open() that happens AFTER an
  // await — the call is no longer inside the user gesture. Open the window
  // synchronously first, then point it at the blob once it arrives.
  const win = window.open("", "_blank", "noopener");
  try {
    const safePath = String(filePath).replace(/^\/+/, "");
    const blob = await api.getBlob(`/files/${encodeURIComponent(safePath).replace(/%2F/g, "/")}`);
    const url = window.URL.createObjectURL(blob);
    if (win && !win.closed) {
      win.location = url;
    } else {
      // Popup still blocked — fall back to a same-gesture-less anchor click.
      const a = document.createElement("a");
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    setTimeout(() => window.URL.revokeObjectURL(url), 60_000);
  } catch (e) {
    if (win && !win.closed) win.close();
    throw e;
  }
}

export const api = {
  get:      (path, opts)        => request("GET",    path, null, opts),
  post:     (path, body, opts)  => request("POST",   path, body, opts),
  put:      (path, body, opts)  => request("PUT",    path, body, opts),
  patch:    (path, body, opts)  => request("PATCH",  path, body, opts),
  del:      (path, opts)        => request("DELETE", path, null, opts),
  postForm: (path, form)        => request("POST",   path, form, {}),
  getBlob:  (path)              => request("GET",    path, null, { blob: true }),
};

// ── Legacy axios exports (used by CheckinModal + AuthContext) ─────────────────
import axios from "axios";
import { toast } from "react-toastify";

const axiosInst = axios.create({ baseURL: BASE, timeout: 30000 });
axiosInst.interceptors.request.use(cfg => {
  const t = getToken();
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});
axiosInst.interceptors.response.use(
  r => {
    if (isMutatingMethod(r.config?.method)) emitDataChanged(r.config?.url || "");
    return r;
  },
  err => {
    const status = err.response?.status;
    const url = err.config?.url || "";
    // A 401 from the login/verify endpoints is an expected "bad credentials"
    // response — let the Login page render the message. Only force a logout
    // redirect for 401s on OTHER endpoints (expired/again invalid token).
    const isAuthAttempt = url.includes("/auth/login") || url.includes("/auth/verify-otp");
    if (status === 401 && !isAuthAttempt) {
      localStorage.removeItem("lms_token");
      localStorage.removeItem("lms_user");
      window.location.href = "/login";
    } else if (status === 403) {
      toast.error("Access denied.");
    } else if (status === 500) {
      toast.error("Server error. Please try again.");
    }
    return Promise.reject(err);
  }
);

export const authAPI = {
  login:          d  => axiosInst.post("/auth/login", d),
  verifyOtp:      d  => axiosInst.post("/auth/verify-otp", d),
  logout:         () => axiosInst.post("/auth/logout"),
  getMe:          () => axiosInst.get("/auth/me"),
  changePassword: d  => axiosInst.put("/auth/change-password", d),
  listUsers:      () => axiosInst.get("/auth/users"),
  createUser:     d  => axiosInst.post("/auth/users", d),
  toggleUser:     id => axiosInst.put(`/auth/users/${id}/toggle`),
  updatePermissions: (id, permissions) => axiosInst.put(`/auth/users/${id}/permissions`, { permissions }),
  setOtpMode:     (id, d) => axiosInst.put(`/auth/users/${id}/otp-mode`, d),
  resetPassword:  (id, new_password) => axiosInst.put(`/auth/users/${id}/reset-password`, { new_password }),
  permissionsCatalog: () => axiosInst.get("/auth/permissions-catalog"),
  securityStatus: () => axiosInst.get("/auth/security-status"),
};

export const customersAPI = {
  list:         params => axiosInst.get("/customers", { params }),
  get:          id     => axiosInst.get(`/customers/${id}`),
  create:       d      => axiosInst.post("/customers", d),
  update:       (id,d) => axiosInst.put(`/customers/${id}`, d),
  autocomplete: phone  => axiosInst.get("/customers/autocomplete", { params: { phone } }),
};

export const roomsAPI = {
  list:         params => axiosInst.get("/rooms", { params }),
  get:          id     => axiosInst.get(`/rooms/${id}`),
  available:    type   => axiosInst.get("/rooms/available", { params: { type } }),
  updateStatus: (id,d) => axiosInst.put(`/rooms/${id}/status`, d),
  create:       d      => axiosInst.post("/rooms", d),
};

export const checkinsAPI = {
  list:     params => axiosInst.get("/checkins", { params }),
  get:      id     => axiosInst.get(`/checkins/${id}`),
  create:   fd     => axiosInst.post("/checkins", fd, { headers: { "Content-Type": "multipart/form-data" } }),
  checkout: (id,d) => axiosInst.put(`/checkins/${id}/checkout`, d),
};

export const alertsAPI = {
  list:       params => axiosInst.get("/alerts", { params }),
  sendCustom: d      => axiosInst.post("/alerts/custom", d),
  retry:      id     => axiosInst.post(`/alerts/${id}/retry`),
  stats:      ()     => axiosInst.get("/alerts/stats"),
};

export const reportsAPI = {
  dashboard: ()      => axiosInst.get("/reports/dashboard"),
  summary:   params  => axiosInst.get("/reports/summary", { params }),
  occupancy: params  => axiosInst.get("/reports/occupancy", { params }),
  revenue:   params  => axiosInst.get("/reports/revenue", { params }),
  export:    params  => axiosInst.get("/reports/export", { params, responseType: "blob" }),
};

export const settingsAPI = {
  getAll:     ()     => axiosInst.get("/settings"),
  getPublic:  ()     => axios.get("/api/settings/public"),
  update:     (k,v)  => axiosInst.put(`/settings/${k}`, { value: v }),
  bulkUpdate: s      => axiosInst.put("/settings", { settings: s }),
  uploadLogo: fd     => axiosInst.post("/settings/logo", fd, { headers: { "Content-Type": "multipart/form-data" } }),
};

export const importAPI = {
  preview: fd => axiosInst.post("/import/preview", fd, { headers: { "Content-Type": "multipart/form-data" } }),
  process: fd => axiosInst.post("/import/process", fd, { headers: { "Content-Type": "multipart/form-data" } }),
};

export const agenciesAPI = {
  list:                  ()       => axiosInst.get("/agencies"),
  get:                   id       => axiosInst.get(`/agencies/${id}`),
  create:                body     => axiosInst.post("/agencies", body),
  update:                (id, b)  => axiosInst.put(`/agencies/${id}`, b),
  setStatus:             (id, s)  => axiosInst.put(`/agencies/${id}/status`, { status: s }),
  regenerateSecret:      id       => axiosInst.post(`/agencies/${id}/regenerate-secret`),
  regenerateWebhookSec:  id       => axiosInst.post(`/agencies/${id}/regenerate-webhook-secret`),
  apiCalls:              (id, p)  => axiosInst.get(`/agencies/${id}/api-calls`, { params: p }),
  bookings:              (id, p)  => axiosInst.get(`/agencies/${id}/bookings`, { params: p }),
};

export const bookingsAPI = {
  list:             p             => axiosInst.get("/bookings", { params: p }),
  get:              id            => axiosInst.get(`/bookings/${id}`),
  upcomingArrivals: (days = 7)    => axiosInst.get("/bookings/upcoming-arrivals", { params: { days } }),
  create:           body          => axiosInst.post("/bookings", body),
  update:           (id, body)    => axiosInst.put(`/bookings/${id}`, body),
  cancel:           (id, body)    => axiosInst.put(`/bookings/${id}/cancel`, body),
  checkinPrefill:   id            => axiosInst.get(`/bookings/${id}/checkin-prefill`),
  markCheckedIn:    (id, body)    => axiosInst.put(`/bookings/${id}/mark-checked-in`, body),
};

export const auditAPI = {
  list: p => axiosInst.get("/audit", { params: p }),
};

export default axiosInst;

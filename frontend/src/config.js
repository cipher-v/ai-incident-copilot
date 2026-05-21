const runtimeConfig =
  typeof window !== "undefined" && window.__APP_CONFIG__ ? window.__APP_CONFIG__ : {};

const defaultApiBaseUrl =
  typeof window !== "undefined"
    ? `http://${window.location.hostname || "localhost"}:8000`
    : "http://localhost:8000";

export const API_BASE_URL =
  runtimeConfig.VITE_API_BASE_URL || import.meta.env.VITE_API_BASE_URL || defaultApiBaseUrl;

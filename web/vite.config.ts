import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev the API runs on :8000 (uv run uvicorn --factory medscribe.api.demo:app_factory).
const api = "http://localhost:8000";
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/demo": api, "/c2": api, "/health": api } },
});

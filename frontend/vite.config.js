import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
// Dev: UI on :5173, forwards /api to FastAPI on :8000. Prod: FastAPI serves frontend/dist.
export default defineConfig({
  plugins: [react()],
  test: { environment: "jsdom", globals: true, setupFiles: "./src/setup.js" },
  server: { proxy: { "/api": "http://127.0.0.1:8000", "/dsn": { target: "https://eyes.nasa.gov", changeOrigin: true } } },
});

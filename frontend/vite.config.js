import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  // The browser only ever talks to its own origin, so cookies and CSRF just work.
  const proxy = { "/api": env.API_PROXY_TARGET || "http://127.0.0.1:8000" };
  return { plugins: [react(), tailwindcss()], server: { proxy }, preview: { proxy } };
});

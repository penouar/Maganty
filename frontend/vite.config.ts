import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built into app/static/dist and served by FastAPI. In dev, /api is proxied to the backend.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../app/static/dist", emptyOutDir: true, sourcemap: false },
  server: { proxy: { "/api": "http://localhost:8000" } },
});

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // The browser only talks to Vite; Vite forwards API calls to the backend.
    proxy: { "/api": { target: "http://127.0.0.1:8765", ws: true } },
  },
});

import { resolve } from "node:path";
import { defineConfig } from "vite";

// Port tetap supaya cocok dengan devUrl di src-tauri/tauri.conf.json
export default defineConfig({
  clearScreen: false,
  server: { port: 1420, strictPort: true },
  build: {
    target: "es2022",
    chunkSizeWarningLimit: 1200,
    // Dua halaman: Yuna di desktop (index) dan jendela Pengaturan
    rollupOptions: { input: { main: resolve(import.meta.dirname, "index.html"), settings: resolve(import.meta.dirname, "settings.html") } },
  },
  test: { environment: "node" },
});

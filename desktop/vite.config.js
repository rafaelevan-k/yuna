import { defineConfig } from "vite";

// Port tetap supaya cocok dengan devUrl di src-tauri/tauri.conf.json
export default defineConfig({
  clearScreen: false,
  server: { port: 1420, strictPort: true },
  build: { target: "es2022", chunkSizeWarningLimit: 1200 },
  test: { environment: "node" },
});

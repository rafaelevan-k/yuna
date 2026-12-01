/**
 * Jembatan ke jendela Tauri: posisi kursor di seluruh layar, tembus-klik, fokus.
 * Di browser biasa (npm run dev tanpa Tauri) kursor dibaca dari event mouse,
 * jadi tampilan & animasi tetap bisa dicoba.
 */
const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

export async function createDesktop() {
  const cursor = { x: -1e4, y: -1e4 };

  if (!isTauri) {
    addEventListener("pointermove", (e) => {
      cursor.x = e.clientX;
      cursor.y = e.clientY;
    });
    return { cursor, isTauri, setInteractive() {}, focus() {}, on() {}, backendStatus: async () => "ready", hideFromCapture() {} };
  }

  const { getCurrentWindow, cursorPosition } = await import("@tauri-apps/api/window");
  const { invoke } = await import("@tauri-apps/api/core");
  const { listen } = await import("@tauri-apps/api/event");
  const win = getCurrentWindow();
  let origin = await win.outerPosition();
  let scale = await win.scaleFactor();
  let ignoring = true;

  async function refresh() {
    origin = await win.outerPosition();
    scale = await win.scaleFactor();
  }
  win.onScaleChanged(async () => {
    await invoke("refit");
    await refresh();
  });
  win.onMoved(refresh);
  win.onResized(refresh);

  // Kursor dibaca ~60x per detik, juga saat jendela sedang tembus-klik
  (async function poll() {
    for (;;) {
      try {
        const p = await cursorPosition();
        cursor.x = (p.x - origin.x) / scale;
        cursor.y = (p.y - origin.y) / scale;
      } catch {
        // abaikan, coba lagi
      }
      await new Promise((r) => setTimeout(r, 16));
    }
  })();

  return {
    cursor,
    isTauri,
    /** true = jendela menangkap klik (kursor di atas Yuna / gelembung chat). */
    setInteractive(on) {
      if (on === !ignoring) return;
      ignoring = !on;
      win.setIgnoreCursorEvents(!on);
    },
    focus() {
      return win.setFocus();
    },
    /** Event dari sisi Rust: "summon" (shortcut), "backend" (status backend). */
    on(name, callback) {
      return listen(name, (e) => callback(e.payload));
    },
    /** "starting" | "ready" | pesan error saat menyalakan backend. */
    backendStatus() {
      return invoke("backend_status");
    },
    /** true = Yuna tidak ikut terekam screenshot (selama menunggu jawaban). */
    hideFromCapture(hidden) {
      return invoke("set_capture_hidden", { hidden }).catch((err) => console.warn("capture:", err));
    },
  };
}

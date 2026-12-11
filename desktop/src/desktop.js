/**
 * Jembatan ke jendela Tauri: posisi kursor di seluruh layar, tembus-klik, fokus.
 * Di browser biasa (npm run dev tanpa Tauri) kursor dibaca dari event mouse,
 * jadi tampilan & animasi tetap bisa dicoba.
 */
const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

export async function createDesktop() {
  const cursor = { x: -1e4, y: -1e4 };

  if (!isTauri) {
    let lastInput = performance.now();
    for (const type of ["pointermove", "pointerdown", "keydown", "wheel"])
      addEventListener(type, () => (lastInput = performance.now()), { passive: true });
    addEventListener("pointermove", (e) => {
      cursor.x = e.clientX;
      cursor.y = e.clientY;
    });
    return {
      cursor,
      isTauri,
      setInteractive() {},
      focus() {},
      on() {},
      backendStatus: async () => "ready",
      hideFromCapture() {},
      // Dev di browser: jendela & musik bisa disimulasikan lewat window.__fakeSurroundings
      async surroundings(perch) {
        const fake = window.__fakeSurroundings ?? {};
        const idle = (performance.now() - lastInput) / 1000;
        return {
          ledge: fake.ledge ?? null,
          perch: perch == null ? undefined : fake.ledge?.id === perch ? fake.ledge : null,
          idleSecs: fake.idleSecs ?? idle,
          music: Boolean(fake.music),
        };
      },
    };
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
    /**
     * Sekitar Yuna: jendela aktif (ledge), jendela yang sedang didudukinya (perch, id-nya
     * dikirim), lama PC tidak disentuh, dan apakah Spotify/Apple Music sedang memutar lagu.
     * Koordinat jendela diubah ke px CSS jendela Yuna.
     */
    async surroundings(perch) {
      const s = await invoke("surroundings", { perch: perch ?? null });
      const local = (r) =>
        r && { id: r.id, left: (r.left - origin.x) / scale, right: (r.right - origin.x) / scale, top: (r.top - origin.y) / scale };
      return {
        ledge: local(s.ledge),
        perch: perch == null ? undefined : local(s.perch),
        idleSecs: s.idle_secs,
        music: s.music,
      };
    },
    /** true = Yuna tidak ikut terekam screenshot (selama menunggu jawaban). */
    hideFromCapture(hidden) {
      return invoke("set_capture_hidden", { hidden }).catch((err) => console.warn("capture:", err));
    },
  };
}

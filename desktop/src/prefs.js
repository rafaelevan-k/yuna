/**
 * Preferensi Yuna Desktop (jalan-jalan / diam, ukuran). Disimpan di localStorage, yang
 * dipakai bersama oleh jendela Yuna dan jendela Pengaturan (origin sama). Perubahan dari
 * Pengaturan dikirim ke jendela Yuna lewat event "prefs" supaya langsung terlihat.
 */
const KEY = "yuna_desktop_prefs";
export const DEFAULT_PREFS = Object.freeze({ roam: true, scale: 1 });

export function loadPrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
    return {
      roam: typeof saved.roam === "boolean" ? saved.roam : DEFAULT_PREFS.roam,
      scale: Number.isFinite(saved.scale) ? saved.scale : DEFAULT_PREFS.scale,
    };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export function savePrefs(prefs) {
  const clean = { ...loadPrefs(), ...prefs };
  localStorage.setItem(KEY, JSON.stringify(clean));
  return clean;
}

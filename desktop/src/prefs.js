/**
 * Preferensi Yuna Desktop (jalan-jalan / diam, ukuran, seluruh / setengah badan, outfit,
 * kecepatan jalan, sudut pandang). Disimpan di localStorage, yang
 * dipakai bersama oleh jendela Yuna dan jendela Pengaturan (origin sama). Perubahan dari
 * Pengaturan dikirim ke jendela Yuna lewat event "prefs" supaya langsung terlihat.
 */
const KEY = "yuna_desktop_prefs";
/** Outfit Yuna: masing-masing satu file VRM di desktop/public. */
export const OUTFITS = Object.freeze({
  qipao: { label: "Qipao", model: "/Yuna_lite.vrm" },
  bikini: { label: "Bikini", model: "/Yuna_bikini.vrm" },
});
export const DEFAULT_PREFS = Object.freeze({ roam: true, scale: 1, framing: "full", outfit: "qipao", speed: 1, angle: 0 });
export const MIN_SPEED_PCT = 25;
export const MAX_SPEED_PCT = 300;
export const MAX_SCALE_PCT = 250;

export function loadPrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
    return {
      roam: typeof saved.roam === "boolean" ? saved.roam : DEFAULT_PREFS.roam,
      scale: Number.isFinite(saved.scale) ? saved.scale : DEFAULT_PREFS.scale,
      framing: saved.framing === "half" ? "half" : "full", // "half" = setengah badan, tidak jalan-jalan
      outfit: Object.hasOwn(OUTFITS, saved.outfit) ? saved.outfit : DEFAULT_PREFS.outfit,
      speed: Number.isFinite(saved.speed) ? saved.speed : DEFAULT_PREFS.speed, // pengali kecepatan jalan
      angle: Number.isFinite(saved.angle) ? ((Math.round(saved.angle) % 360) + 360) % 360 : DEFAULT_PREFS.angle, // derajat, 0 = menghadap depan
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

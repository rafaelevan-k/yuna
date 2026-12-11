/**
 * Preferensi Yuna Desktop (jalan-jalan / diam, ukuran, seluruh / setengah badan, outfit atau model kustom,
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
/**
 * Model kustom hasil upload (disimpan backend): outfit "custom:<id>", jenisnya ("3d" | "2.5d")
 * di `kind`. Model bawaan selalu 3D.
 */
export const CUSTOM_PREFIX = "custom:";
export const isCustomOutfit = (outfit) => /^custom:[0-9a-f]{32}$/.test(String(outfit));
export const DEFAULT_PREFS = Object.freeze({ roam: true, scale: 1, framing: "full", outfit: "qipao", kind: "3d", speed: 1, angle: 0, perch: true, sleep: true, dance: true, wake: false, briefing: true });

/** { url, kind, custom } untuk model yang dipilih. apiBase = alamat backend. */
export function modelSource(prefs, apiBase) {
  if (isCustomOutfit(prefs.outfit)) {
    const id = prefs.outfit.slice(CUSTOM_PREFIX.length);
    return { url: `${apiBase}/api/avatars/${id}/file`, kind: prefs.kind === "2.5d" ? "2.5d" : "3d", custom: true };
  }
  return { url: (OUTFITS[prefs.outfit] ?? OUTFITS[DEFAULT_PREFS.outfit]).model, kind: "3d", custom: false };
}
export const MIN_SPEED_PCT = 25;
export const MAX_SPEED_PCT = 300;
export const MAX_SCALE_PCT = 250;

export function loadPrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
    return {
      roam: typeof saved.roam === "boolean" ? saved.roam : DEFAULT_PREFS.roam,
      // Kegiatan saat idle: duduk di jendela/lantai, tertidur, bergoyang saat ada musik
      perch: typeof saved.perch === "boolean" ? saved.perch : DEFAULT_PREFS.perch,
      sleep: typeof saved.sleep === "boolean" ? saved.sleep : DEFAULT_PREFS.sleep,
      dance: typeof saved.dance === "boolean" ? saved.dance : DEFAULT_PREFS.dance,
      // Wake word "Yuna": mikrofon terus mendengarkan, jadi mati kecuali dinyalakan sendiri
      wake: typeof saved.wake === "boolean" ? saved.wake : DEFAULT_PREFS.wake,
      briefing: typeof saved.briefing === "boolean" ? saved.briefing : DEFAULT_PREFS.briefing, // briefing pagi
      scale: Number.isFinite(saved.scale) ? saved.scale : DEFAULT_PREFS.scale,
      framing: saved.framing === "half" ? "half" : "full", // "half" = setengah badan, tidak jalan-jalan
      outfit: Object.hasOwn(OUTFITS, saved.outfit) || isCustomOutfit(saved.outfit) ? saved.outfit : DEFAULT_PREFS.outfit,
      kind: saved.kind === "2.5d" ? "2.5d" : "3d", // jenis model kustom yang dipilih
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

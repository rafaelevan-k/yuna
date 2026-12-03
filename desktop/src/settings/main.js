/**
 * Jendela Pengaturan Yuna Desktop.
 *  - Yuna di desktop: seluruh / setengah badan, jalan-jalan / diam, ukuran, tampil / sembunyi
 *  - Model AI: penyedia, model, API key (sama dengan web app, lewat backend)
 *  - Persona Yuna: sifat & gaya bicara per mode (sama dengan web app, lewat backend)
 *  - Sistem: mulai bersama Windows, shortcut, mulai ulang backend, buka web app
 */
import "@fontsource/onest/400.css";
import "@fontsource/onest/500.css";
import "@fontsource/onest/600.css";
import "./settings.css";
import { API_BASE } from "../api.js";
import { loadPrefs, savePrefs } from "../prefs.js";

const isTauri = "__TAURI_INTERNALS__" in window;
const tauri = isTauri
  ? { ...(await import("@tauri-apps/api/core")), ...(await import("@tauri-apps/api/event")) }
  : null;
const call = (cmd, args) => (tauri ? tauri.invoke(cmd, args) : Promise.resolve(null));

const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ Yuna di desktop
const stage = document.querySelector(".stage");
const figure = document.querySelector(".figure");
const figureClip = document.querySelector(".figure-clip");
const FRAMING_HINT = {
  full: "Yuna berdiri utuh di atas taskbar dan bisa jalan-jalan.",
  half: "Yuna terlihat dari pinggang ke atas di tepi bawah layar, seperti VTuber. Dia tidak jalan-jalan sendiri, tapi masih bisa kamu geser ke samping.",
};
const stageNote = document.querySelector(".stage-note");
let prefs = loadPrefs();

function renderStage() {
  const half = prefs.framing === "half";
  const roams = prefs.roam && !half;
  stage.dataset.roam = String(roams);
  // Setengah badan: pinggang (y -59 di gambar) tepat di lantai, bagian bawahnya terpotong
  const k = prefs.scale * (half ? 0.7 : 0.5);
  figure.setAttribute("transform", `translate(300 ${half ? 138 + 59 * k : 145}) scale(${k.toFixed(3)})`);
  figureClip.setAttribute("clip-path", half ? "url(#above-floor)" : "");
  const pct = Math.round(prefs.scale * 100);
  $("scale-value").textContent = `${pct}%`;
  $("framing-hint").textContent = FRAMING_HINT[prefs.framing];
  $("roam").disabled = half;
  $("roam-hint").textContent = half
    ? "Tidak berlaku untuk tampilan setengah badan."
    : "Kalau dimatikan, Yuna diam di tempatnya, juga saat dipanggil dengan shortcut. Kamu tetap bisa menggesernya.";
  stageNote.textContent = half
    ? `Setengah badan di tepi bawah layar, ukuran ${pct}%.`
    : roams
      ? `Yuna berjalan-jalan di atas taskbar, ukuran ${pct}%.`
      : `Yuna diam di tempatnya, ukuran ${pct}%.`;
}

function updatePrefs(patch) {
  prefs = savePrefs(patch);
  renderStage();
  tauri?.emit("prefs", prefs); // jendela Yuna langsung menyesuaikan
}

$("roam").checked = prefs.roam;
for (const radio of document.querySelectorAll('input[name="framing"]')) {
  radio.checked = radio.value === prefs.framing;
  radio.addEventListener("change", () => updatePrefs({ framing: radio.value }));
}
$("scale").value = Math.round(prefs.scale * 100);
$("roam").addEventListener("change", (e) => updatePrefs({ roam: e.target.checked }));
$("scale").addEventListener("input", (e) => updatePrefs({ scale: Number(e.target.value) / 100 }));
$("scale-reset").addEventListener("click", () => {
  $("scale").value = 100;
  updatePrefs({ scale: 1 });
});
$("visible").addEventListener("change", (e) => call("set_yuna_visible", { visible: e.target.checked }));
renderStage();

// ------------------------------------------------------------------ Sistem
function setStatus(el, text, error = false) {
  el.textContent = text;
  el.classList.toggle("error", error);
}

const state = (await call("desktop_state")) ?? { autostart: false, visible: true };
$("autostart").checked = state.autostart;
$("visible").checked = state.visible;

$("autostart").addEventListener("change", async (e) => {
  try {
    e.target.checked = Boolean(await call("set_autostart", { enabled: e.target.checked }));
  } catch (err) {
    e.target.checked = !e.target.checked;
    setStatus($("system-status"), `Gagal mengubah: ${err}`, true);
  }
});
$("restart").addEventListener("click", async () => {
  await call("restart_backend");
  setStatus($("system-status"), "Backend sedang dimulai ulang. Tunggu beberapa detik.");
  setTimeout(loadSettings, 4000);
});
$("open-web").addEventListener("click", () => call("open_web_app"));

// ------------------------------------------------------------------ Model AI
const form = $("model-form");
const keyInput = $("api-key");
let settings = null;

async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, options);
  } catch {
    throw new Error("offline");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail;
    throw new Error(detail || `Server error (${res.status})`);
  }
  return data;
}

async function loadSettings() {
  try {
    settings = await api("/api/settings");
  } catch {
    $("offline").hidden = false;
    form.hidden = true;
    $("persona-form").hidden = true;
    return;
  }
  $("offline").hidden = true;
  form.hidden = false;
  loadPersona();
  const select = $("provider");
  select.replaceChildren(
    ...Object.entries(settings.providers).map(([id, p]) => new Option(p.label, id)),
  );
  select.value = settings.model.provider;
  renderProvider(true);
}

function current() {
  return settings.providers[$("provider").value];
}

/** Isi model & kolom key untuk penyedia yang dipilih. keepModel = pakai model tersimpan. */
function renderProvider(keepModel = false) {
  const id = $("provider").value;
  const p = current();
  $("models").replaceChildren(...p.models.map((m) => new Option(m)));
  $("model").value = keepModel && id === settings.model.provider ? settings.model.model : p.default_model || "";
  $("key-confirm").hidden = true;
  keyInput.value = "";

  const locked = p.key_source === "saved";
  $("key-field").hidden = !p.needs_key && !p.key_configured;
  keyInput.disabled = locked;
  keyInput.placeholder = locked ? `${p.key_masked}  (klik Hapus untuk mengganti)` : "Tempel API key di sini";
  $("key-delete").hidden = !locked;
  $("key-hint").textContent = locked
    ? "Key tersimpan di komputer ini dan hanya ditampilkan tersamar."
    : p.key_source === "env"
      ? `Key diambil dari variabel lingkungan ${p.env_key}. Isi di sini untuk menggantinya.`
      : id === "custom"
        ? "Atur Base URL penyedia Custom di web app."
        : "Key disimpan di komputer ini, tidak dikirim ke mana pun selain penyedianya.";
  setStatus($("model-status"), "");
}

$("provider").addEventListener("change", () => renderProvider());
$("retry").addEventListener("click", loadSettings);

$("key-delete").addEventListener("click", () => {
  $("key-confirm").hidden = false;
  $("key-confirm-no").focus();
});
$("key-confirm-no").addEventListener("click", () => {
  $("key-confirm").hidden = true;
  $("key-delete").focus();
});
$("key-confirm-yes").addEventListener("click", async () => {
  const id = $("provider").value;
  try {
    settings = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear_keys: [id] }),
    });
    renderProvider(true);
    setStatus($("model-status"), "Key dihapus. Tempel key baru lalu simpan.");
    keyInput.focus();
  } catch (err) {
    setStatus($("model-status"), err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message, true);
  }
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = $("provider").value;
  const p = current();
  const key = keyInput.value.trim();
  const model = $("model").value.trim();
  if (!model) return setStatus($("model-status"), "Isi nama model dulu.", true);
  if (p.needs_key && !p.key_configured && !key)
    return setStatus($("model-status"), `Masukkan API key ${p.label} dulu.`, true);

  const patch = { model: { provider: id, model } };
  if (key) patch.providers = { [id]: { api_key: key } };
  $("save").disabled = true;
  try {
    settings = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    renderProvider(true);
    setStatus($("model-status"), `Tersimpan. Yuna sekarang memakai ${p.label}, ${model}.`);
  } catch (err) {
    setStatus($("model-status"), err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message, true);
  } finally {
    $("save").disabled = false;
  }
});

// ------------------------------------------------------------------ Persona
const personaInput = $("persona");
let persona = { chat: "", coding: "" }; // isi editor per mode (belum tentu tersimpan)

const personaMode = () => document.querySelector('input[name="persona-mode"]:checked').value;
const personaDefault = (mode) => settings?.persona_defaults?.[mode] ?? "";

/** Isi editor dari server. Kosong di server = memakai bawaan, jadi tampilkan teks bawaannya. */
function loadPersona() {
  for (const mode of ["chat", "coding"]) persona[mode] = settings.persona?.[mode] || personaDefault(mode);
  $("persona-form").hidden = false;
  renderPersona();
}

function renderPersona() {
  const mode = personaMode();
  personaInput.value = persona[mode];
  renderPersonaMeta();
}

function renderPersonaMeta() {
  const mode = personaMode();
  const isDefault = personaInput.value.trim() === personaDefault(mode);
  $("persona-reset").disabled = isDefault;
  $("persona-reset").textContent = isDefault ? "Memakai bawaan" : "Kembalikan ke bawaan";
  $("persona-count").textContent = `${personaInput.value.length.toLocaleString("id-ID")}/8.000`;
}

for (const radio of document.querySelectorAll('input[name="persona-mode"]')) {
  radio.addEventListener("change", renderPersona);
}
personaInput.addEventListener("input", () => {
  persona[personaMode()] = personaInput.value;
  renderPersonaMeta();
  setStatus($("persona-status"), "");
});
$("persona-reset").addEventListener("click", () => {
  persona[personaMode()] = personaDefault(personaMode());
  renderPersona();
  personaInput.focus();
});

$("persona-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("persona-save").disabled = true;
  try {
    settings = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ persona }),
    });
    loadPersona();
    setStatus($("persona-status"), "Tersimpan. Yuna memakai persona ini mulai pesan berikutnya.");
  } catch (err) {
    setStatus($("persona-status"), err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message, true);
  } finally {
    $("persona-save").disabled = false;
  }
});

loadSettings();

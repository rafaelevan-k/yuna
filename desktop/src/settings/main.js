/**
 * Jendela Pengaturan Yuna Desktop.
 *  - Yuna di desktop: jalan-jalan / diam, ukuran, tampil / sembunyi (langsung berlaku)
 *  - Model AI: penyedia, model, API key (sama dengan web app, lewat backend)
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
const stageNote = document.querySelector(".stage-note");
let prefs = loadPrefs();

function renderStage() {
  stage.dataset.roam = String(prefs.roam);
  figure.setAttribute("transform", `translate(300 145) scale(${(prefs.scale * 0.62).toFixed(3)})`); // muat di panggung sampai 180%
  const pct = Math.round(prefs.scale * 100);
  $("scale-value").textContent = `${pct}%`;
  stageNote.textContent = prefs.roam
    ? `Yuna berjalan-jalan di atas taskbar, ukuran ${pct}%.`
    : `Yuna diam di tempatnya, ukuran ${pct}%.`;
}

function updatePrefs(patch) {
  prefs = savePrefs(patch);
  renderStage();
  tauri?.emit("prefs", prefs); // jendela Yuna langsung menyesuaikan
}

$("roam").checked = prefs.roam;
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
    return;
  }
  $("offline").hidden = true;
  form.hidden = false;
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

loadSettings();

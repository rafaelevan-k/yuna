/**
 * Jendela Pengaturan Yuna Desktop.
 *  - Penampilan: outfit, seluruh / setengah badan, ukuran, sudut pandang, model kustom (upload VRM)
 *  - Gerakan: jalan-jalan / diam, kecepatan jalan
 *  - Pengingat: daftar pengingat aktif, hapus, dan tambah
 *  - Memori: nama panggilan, ingat otomatis, dan daftar ingatan Yuna (ubah / hapus / tambah)
 *  - Otak AI: penyedia, model, API key, dan persona per mode (sama dengan web app, lewat backend)
 *  - Sistem: tampil / sembunyi, mulai bersama Windows, shortcut, mulai ulang backend, buka web app
 */
import "@fontsource/onest/400.css";
import "@fontsource/onest/500.css";
import "@fontsource/onest/600.css";
import "./settings.css";
import { API_BASE, deleteAvatar, listAvatars, uploadAvatar } from "../api.js";
import { CUSTOM_PREFIX, DEFAULT_PREFS, isCustomOutfit, loadPrefs, savePrefs } from "../prefs.js";
import { AVATAR_KINDS, vrmProblem } from "../vrm.js";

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
  $("speed-value").textContent = `${Math.round(prefs.speed * 100)}%`;
  $("angle-value").textContent = angleText(prefs.angle);
  $("roam").disabled = half;
  $("perch").disabled = half; // setengah badan tidak bisa duduk
  $("speed").disabled = !roams;
  $("roam-hint").textContent = half
    ? "Tidak berlaku untuk tampilan setengah badan."
    : "Kalau dimatikan, Yuna diam di tempatnya, juga saat dipanggil dengan shortcut. Kamu tetap bisa menggesernya.";
  stageNote.textContent = half
    ? `Setengah badan di tepi bawah layar, ukuran ${pct}%.`
    : roams
      ? `Yuna berjalan-jalan di atas taskbar, ukuran ${pct}%.`
      : `Yuna diam di tempatnya, ukuran ${pct}%.`;
}

/** "0° · depan", "180° · belakang", sisanya angka saja. */
function angleText(deg) {
  const name = { 0: "depan", 90: "samping", 180: "belakang", 270: "samping" }[deg];
  return name ? `${deg}° · ${name}` : `${deg}°`;
}

function updatePrefs(patch) {
  prefs = savePrefs(patch);
  renderStage();
  tauri?.emit("prefs", prefs); // jendela Yuna langsung menyesuaikan
}

$("roam").checked = prefs.roam;
for (const id of ["perch", "sleep", "dance", "wake", "briefing"]) {
  $(id).checked = prefs[id];
  $(id).addEventListener("change", (e) => updatePrefs({ [id]: e.target.checked }));
}
for (const radio of document.querySelectorAll('input[name="outfit"]')) {
  radio.checked = radio.value === prefs.outfit;
  radio.addEventListener("change", () => updatePrefs({ outfit: radio.value, kind: "3d" }));
}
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
$("speed").value = Math.round(prefs.speed * 100);
$("speed").addEventListener("input", (e) => updatePrefs({ speed: Number(e.target.value) / 100 }));
$("speed-reset").addEventListener("click", () => {
  $("speed").value = 100;
  updatePrefs({ speed: 1 });
});
$("angle").value = prefs.angle;
$("angle").addEventListener("input", (e) => updatePrefs({ angle: Number(e.target.value) }));
$("angle-reset").addEventListener("click", () => {
  $("angle").value = 0;
  updatePrefs({ angle: 0 });
});
$("visible").addEventListener("change", (e) => call("set_yuna_visible", { visible: e.target.checked }));
renderStage();

// ------------------------------------------------------------------ model kustom
/**
 * Model VRM yang diupload disimpan backend (data/avatars), jadi cukup diupload sekali.
 * Memilih model kustom = outfit "custom:<id>" + jenisnya (2.5D / 3D) di preferensi.
 */
const avatarList = $("avatar-list");
const avatarForm = $("avatar-form");
const avatarFile = $("avatar-file");
let avatars = [];

const sizeText = (bytes) =>
  bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toLocaleString("id-ID", { maximumFractionDigits: 1 })} MB`
    : `${Math.ceil(bytes / 1024)} KB`;

function useOutfit(outfit, kind = "3d") {
  updatePrefs({ outfit, kind });
  for (const radio of document.querySelectorAll('input[name="outfit"]')) radio.checked = radio.value === outfit;
}

async function loadAvatars() {
  try {
    avatars = await listAvatars();
  } catch {
    $("avatars-offline").hidden = false;
    $("avatars-panel").hidden = true;
    return;
  }
  $("avatars-offline").hidden = true;
  $("avatars-panel").hidden = false;
  // Model terpilih sudah dihapus (mis. dari jendela lain): kembali ke outfit bawaan
  if (isCustomOutfit(prefs.outfit) && !avatars.some((a) => CUSTOM_PREFIX + a.id === prefs.outfit))
    useOutfit(DEFAULT_PREFS.outfit);
  renderAvatars();
}

function renderAvatars() {
  avatarList.replaceChildren(...avatars.map(avatarItem));
  $("avatar-empty").hidden = avatars.length > 0;
}

/** Satu baris model: pilih (radio, satu grup dengan outfit bawaan), nama, jenis, ukuran, hapus. */
function avatarItem(avatar) {
  const value = CUSTOM_PREFIX + avatar.id;
  const el = (tag, props) => Object.assign(document.createElement(tag), props);
  const li = el("li");
  const label = el("label");
  const radio = el("input", { type: "radio", name: "outfit", value, checked: prefs.outfit === value });
  radio.addEventListener("change", () => {
    useOutfit(value, avatar.kind);
    setStatus($("avatar-list-status"), `Yuna sekarang memakai model "${avatar.name}".`);
  });
  label.append(
    radio,
    el("span", { className: "name", textContent: avatar.name }),
    el("span", { className: "badge", textContent: AVATAR_KINDS[avatar.kind]?.label ?? avatar.kind }),
    el("span", { className: "meta", textContent: sizeText(avatar.size) }),
  );

  const remove = el("button", { type: "button", className: "link", textContent: "Hapus" });
  remove.setAttribute("aria-label", `Hapus model ${avatar.name}`);
  const yes = el("button", { type: "button", className: "danger", textContent: "Ya, hapus" });
  const no = el("button", { type: "button", className: "secondary", textContent: "Batal" });
  const actions = el("div", { className: "actions" });
  actions.append(yes, no);
  const confirm = el("div", { className: "confirm", hidden: true });
  confirm.append(
    el("p", {
      textContent: `Hapus model "${avatar.name}"? Filenya ikut terhapus dari komputer ini, jadi perlu diupload lagi kalau ingin memakainya.`,
    }),
    actions,
  );

  remove.addEventListener("click", () => {
    confirm.hidden = false;
    no.focus();
  });
  no.addEventListener("click", () => {
    confirm.hidden = true;
    remove.focus();
  });
  yes.addEventListener("click", async () => {
    yes.disabled = true;
    try {
      await deleteAvatar(avatar.id);
      avatars = avatars.filter((a) => a.id !== avatar.id);
      if (prefs.outfit === value) useOutfit(DEFAULT_PREFS.outfit);
      renderAvatars();
      setStatus($("avatar-list-status"), `Model "${avatar.name}" dihapus.`);
    } catch (err) {
      yes.disabled = false;
      setStatus($("avatar-list-status"), err.message, true);
    }
  });
  li.append(label, remove, confirm);
  return li;
}

const avatarKind = () => document.querySelector('input[name="avatar-kind"]:checked')?.value ?? null;

/** Langkah upload: pilih jenis (2.5D / 3D) dulu, baru nama dan file muncul. */
function showAvatarForm(open) {
  avatarForm.reset();
  avatarForm.hidden = !open;
  $("avatar-add").hidden = open;
  $("avatar-details").hidden = true;
  $("avatar-progress").hidden = true;
  $("avatar-kind-hint").textContent = "Pilih dulu jenisnya, lalu isi nama dan pilih file.";
  renderFileName();
  setStatus($("avatar-status"), "");
  if (open) avatarForm.querySelector('input[name="avatar-kind"]').focus();
}

function renderFileName() {
  const file = avatarFile.files?.[0];
  $("avatar-file-name").textContent = file ? `${file.name} (${sizeText(file.size)})` : "Belum ada file dipilih";
  $("avatar-file-name").classList.toggle("chosen", Boolean(file));
}

$("avatar-add").addEventListener("click", () => {
  setStatus($("avatar-list-status"), "");
  showAvatarForm(true);
});
$("avatar-cancel").addEventListener("click", () => {
  showAvatarForm(false);
  $("avatar-add").focus();
});
$("avatars-retry").addEventListener("click", loadAvatars);

for (const radio of document.querySelectorAll('input[name="avatar-kind"]')) {
  radio.addEventListener("change", () => {
    const first = $("avatar-details").hidden;
    $("avatar-details").hidden = false;
    $("avatar-kind-hint").textContent = AVATAR_KINDS[radio.value].hint;
    if (first) $("avatar-name").focus();
  });
}

// File yang bukan VRM langsung ditolak di sini, sebelum ada yang dikirim ke backend
avatarFile.addEventListener("change", async () => {
  const file = avatarFile.files?.[0];
  setStatus($("avatar-status"), "");
  if (file) {
    const problem = await vrmProblem(file);
    if (problem) {
      avatarFile.value = "";
      setStatus($("avatar-status"), `${problem} "${file.name}" tidak dipakai.`, true);
    }
  }
  renderFileName();
});

avatarForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const kind = avatarKind();
  const name = $("avatar-name").value.replace(/\s+/g, " ").trim();
  const file = avatarFile.files?.[0];
  if (!kind) return setStatus($("avatar-status"), "Pilih jenis model dulu: 2.5D atau 3D.", true);
  if (!name) {
    $("avatar-name").focus();
    return setStatus($("avatar-status"), "Isi nama model dulu.", true);
  }
  if (avatars.some((a) => a.name.toLocaleLowerCase() === name.toLocaleLowerCase()))
    return setStatus($("avatar-status"), `Sudah ada model bernama "${name}". Pakai nama lain.`, true);
  const problem = await vrmProblem(file);
  if (problem) {
    avatarFile.value = "";
    renderFileName();
    return setStatus($("avatar-status"), problem, true);
  }

  const progress = $("avatar-progress");
  progress.hidden = false;
  progress.value = 0;
  $("avatar-upload").disabled = true;
  $("avatar-cancel").disabled = true;
  setStatus($("avatar-status"), "Mengupload…");
  try {
    const avatar = await uploadAvatar({ name, kind, file }, (done) => {
      progress.value = done;
      setStatus($("avatar-status"), done < 1 ? `Mengupload… ${Math.round(done * 100)}%` : "Memeriksa model…");
    });
    avatars = [...avatars, avatar];
    useOutfit(CUSTOM_PREFIX + avatar.id, avatar.kind);
    showAvatarForm(false);
    renderAvatars();
    setStatus($("avatar-list-status"), `Model "${avatar.name}" tersimpan dan langsung dipakai Yuna.`);
  } catch (err) {
    progress.hidden = true;
    setStatus($("avatar-status"), err.message, true);
  } finally {
    $("avatar-upload").disabled = false;
    $("avatar-cancel").disabled = false;
  }
});

// ------------------------------------------------------------------ pengingat
/** Pengingat aktif dari backend: dibuat lewat chat/suara atau form di sini. */
let reminders = [];

const pad2 = (n) => String(n).padStart(2, "0");
const clockText = (d) => `${pad2(d.getHours())}.${pad2(d.getMinutes())}`;

function whenText(iso) {
  const due = new Date(iso);
  const today = new Date();
  const days = Math.round(
    (new Date(due.getFullYear(), due.getMonth(), due.getDate()) - new Date(today.getFullYear(), today.getMonth(), today.getDate())) /
      86_400_000,
  );
  if (days === 0) return `Hari ini ${clockText(due)}`;
  if (days === 1) return `Besok ${clockText(due)}`;
  const date = due.toLocaleDateString("id-ID", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: due.getFullYear() === today.getFullYear() ? undefined : "numeric",
  });
  return `${date} ${clockText(due)}`;
}

function repeatText(minutes) {
  if (!minutes) return "";
  if (minutes % 10080 === 0) return minutes === 10080 ? "tiap minggu" : `tiap ${minutes / 10080} minggu`;
  if (minutes % 1440 === 0) return minutes === 1440 ? "tiap hari" : `tiap ${minutes / 1440} hari`;
  if (minutes % 60 === 0) return minutes === 60 ? "tiap jam" : `tiap ${minutes / 60} jam`;
  return `tiap ${minutes} menit`;
}

async function loadReminders() {
  try {
    reminders = (await api("/api/reminders")).reminders;
  } catch {
    $("reminders-offline").hidden = false;
    $("reminders-panel").hidden = true;
    return;
  }
  $("reminders-offline").hidden = true;
  $("reminders-panel").hidden = false;
  renderReminders();
}

function renderReminders() {
  const el = (tag, props) => Object.assign(document.createElement(tag), props);
  $("reminder-list").replaceChildren(
    ...reminders.map((r) => {
      const li = el("li");
      const what = el("div", { className: "what" });
      const repeat = repeatText(r.repeat_minutes);
      what.append(
        el("strong", { textContent: r.text || "(tanpa catatan)" }),
        el("span", { textContent: repeat ? `${repeat}, berikutnya ${whenText(r.due_at).toLowerCase()}` : whenText(r.due_at) }),
      );
      const remove = el("button", { type: "button", className: "link", textContent: "Hapus" });
      remove.setAttribute("aria-label", `Hapus pengingat ${r.text}`);
      remove.addEventListener("click", async () => {
        remove.disabled = true;
        try {
          await api(`/api/reminders/${r.id}`, { method: "DELETE" });
          reminders = reminders.filter((x) => x.id !== r.id);
          renderReminders();
          setStatus($("reminder-list-status"), `Pengingat "${r.text || "tanpa catatan"}" dihapus.`);
        } catch (err) {
          remove.disabled = false;
          setStatus($("reminder-list-status"), err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message, true);
        }
      });
      li.append(what, remove);
      return li;
    }),
  );
  $("reminder-empty").hidden = reminders.length > 0;
}

/** Isi awal kolom waktu: 1 jam dari sekarang, dibulatkan ke 5 menit. */
function defaultDue() {
  const d = new Date(Date.now() + 60 * 60_000);
  d.setMinutes(Math.ceil(d.getMinutes() / 5) * 5, 0, 0);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}
$("reminder-due").value = defaultDue();

$("reminder-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("reminder-text").value.replace(/\s+/g, " ").trim();
  const due = new Date($("reminder-due").value);
  const repeat = Number($("reminder-repeat").value) || null;
  if (!text) {
    $("reminder-text").focus();
    return setStatus($("reminder-status"), "Isi dulu soal apa Yuna harus mengingatkan.", true);
  }
  if (Number.isNaN(due.getTime())) return setStatus($("reminder-status"), "Pilih waktunya dulu.", true);
  if (due <= new Date()) return setStatus($("reminder-status"), "Waktunya sudah lewat. Pilih waktu nanti.", true);
  $("reminder-save").disabled = true;
  try {
    const created = await api("/api/reminders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, due_at: due.toISOString(), repeat_minutes: repeat }),
    });
    reminders = [...reminders, created].sort((a, b) => new Date(a.due_at) - new Date(b.due_at));
    renderReminders();
    $("reminder-text").value = "";
    $("reminder-repeat").value = "";
    $("reminder-due").value = defaultDue();
    setStatus($("reminder-status"), `Siap! Yuna akan mengingatkan "${text}" ${whenText(created.due_at).toLowerCase()}.`);
  } catch (err) {
    setStatus($("reminder-status"), err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message, true);
  } finally {
    $("reminder-save").disabled = false;
  }
});
$("reminders-retry").addEventListener("click", loadReminders);
// Pengingat bisa ditambah lewat chat atau sudah diucapkan selagi jendela ini terbuka
addEventListener("focus", loadReminders);
setInterval(() => document.visibilityState === "visible" && loadReminders(), 30_000);

// ------------------------------------------------------------------ kalender
/** Bot Telegram (backend: /api/telegram): notifikasi ke HP dan chat dari HP. */
let telegramPoll = null;

async function loadTelegram() {
  let status;
  try {
    status = await api("/api/telegram");
  } catch {
    $("telegram-offline").hidden = false;
    $("telegram-panel").hidden = true;
    return null;
  }
  $("telegram-offline").hidden = true;
  $("telegram-panel").hidden = false;
  $("telegram-token").placeholder = status.token_set ? "Tersimpan (isi untuk mengganti)" : "123456789:AAH…";
  $("telegram-steps").open = !status.token_set;
  $("telegram-bot").hidden = !status.token_set;
  const bot = status.bot_username ? `@${status.bot_username}` : "";
  $("telegram-bot-name").textContent = bot;
  $("telegram-bot-name2").textContent = bot;
  $("telegram-pair").hidden = status.paired;
  $("telegram-paired").hidden = !status.paired;
  if (status.paired) {
    $("telegram-chat-name").textContent = status.chat_name || "tersambung";
    $("telegram-mode").value = status.mode;
    $("telegram-pair-info").hidden = true;
  }
  return status;
}

function stopTelegramPoll() {
  clearInterval(telegramPoll);
  telegramPoll = null;
}

$("telegram-retry").addEventListener("click", loadTelegram);

$("telegram-token-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const token = $("telegram-token").value.trim();
  if (!token) {
    $("telegram-token").focus();
    return setStatus($("telegram-token-status"), "Tempel token dari @BotFather dulu.", true);
  }
  $("telegram-save").disabled = true;
  setStatus($("telegram-token-status"), "Mengecek token ke Telegram…");
  try {
    const status = await api("/api/telegram/token", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    });
    $("telegram-token").value = "";
    setStatus($("telegram-token-status"), `Bot @${status.bot_username} tersimpan. Sekarang pasangkan HP-mu.`);
    await loadTelegram();
  } catch (err) {
    setStatus($("telegram-token-status"), mailError(err), true);
  } finally {
    $("telegram-save").disabled = false;
  }
});

$("telegram-pair-btn").addEventListener("click", async () => {
  try {
    const { link, expires_in } = await api("/api/telegram/pair", { method: "POST" });
    $("telegram-link").href = link;
    $("telegram-link").textContent = link;
    $("telegram-start").textContent = `/start ${new URL(link).searchParams.get("start")}`;
    $("telegram-pair-info").hidden = false;
    setStatus($("telegram-pair-status"), "Menunggu pesan dari HP…");
    stopTelegramPoll();
    const until = Date.now() + expires_in * 1000;
    telegramPoll = setInterval(async () => {
      const status = await loadTelegram().catch(() => null);
      if (status?.paired) {
        stopTelegramPoll();
        setStatus($("telegram-status"), "HP tersambung! Yuna sudah mengirim salam ke Telegram-mu.");
      } else if (Date.now() > until) {
        stopTelegramPoll();
        setStatus($("telegram-pair-status"), "Link sudah kedaluwarsa. Buat link baru.", true);
      }
    }, 2000);
  } catch (err) {
    setStatus($("telegram-status"), mailError(err), true);
  }
});

$("telegram-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("telegram-link").href);
    setStatus($("telegram-pair-status"), "Link tersalin. Kirim ke HP-mu, lalu buka di sana.");
  } catch {
    setStatus($("telegram-pair-status"), "Gagal menyalin. Salin link-nya manual.", true);
  }
});

$("telegram-mode").addEventListener("change", async (e) => {
  try {
    await api("/api/telegram/mode", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: e.target.value }),
    });
    setStatus($("telegram-status"), "Tersimpan.");
  } catch (err) {
    setStatus($("telegram-status"), mailError(err), true);
    loadTelegram();
  }
});

$("telegram-test").addEventListener("click", async () => {
  $("telegram-test").disabled = true;
  try {
    await api("/api/telegram/test", { method: "POST" });
    setStatus($("telegram-status"), "Pesan uji terkirim. Cek Telegram di HP-mu.");
  } catch (err) {
    setStatus($("telegram-status"), mailError(err), true);
  } finally {
    $("telegram-test").disabled = false;
  }
});

$("telegram-unpair").addEventListener("click", async () => {
  if (!confirm("Lepaskan HP? Notifikasi dan chat dari HP berhenti sampai kamu memasangkannya lagi.")) return;
  await api("/api/telegram/pairing", { method: "DELETE" }).catch((err) => setStatus($("telegram-status"), mailError(err), true));
  setStatus($("telegram-status"), "HP dilepaskan.");
  loadTelegram();
});

$("telegram-disconnect").addEventListener("click", async () => {
  if (!confirm("Hapus bot dari Yuna? Token dan HP yang terpasang ikut dihapus dari komputer ini.")) return;
  stopTelegramPoll();
  await api("/api/telegram", { method: "DELETE" }).catch((err) => setStatus($("telegram-status"), mailError(err), true));
  setStatus($("telegram-token-status"), "Bot dihapus dari Yuna. Kamu bisa menghapus bot-nya di @BotFather dengan /deletebot.");
  loadTelegram();
});

/** Google Calendar (backend: /api/calendar). Login lewat browser; halaman ini memantau statusnya. */
let calendarAuthUrl = "";
let calendarPoll = null;

async function loadCalendar() {
  let status;
  try {
    status = await api("/api/calendar");
  } catch {
    $("calendar-offline").hidden = false;
    $("calendar-panel").hidden = true;
    return;
  }
  $("calendar-offline").hidden = true;
  $("calendar-panel").hidden = false;
  $("calendar-connected").hidden = !status.connected;
  $("calendar-form").hidden = status.connected;
  if (document.activeElement !== $("calendar-client-id")) $("calendar-client-id").value = status.client_id;
  $("calendar-client-secret").placeholder = status.secret_set ? "Tersimpan (isi untuk mengganti)" : "GOCSPX-…";
  if (status.connected) {
    $("calendar-account").textContent = status.account || "Google Calendar";
    $("calendar-remind").value = String(status.remind_minutes);
    loadCalendarEvents();
  }
  return status;
}

async function loadCalendarEvents() {
  const el = (tag, props) => Object.assign(document.createElement(tag), props);
  try {
    const { events } = await api("/api/calendar/events?days=7");
    $("calendar-events").replaceChildren(
      ...events.map((e) => {
        const li = el("li");
        const what = el("div", { className: "what" });
        const day = whenText(e.start);
        const when = e.all_day ? `${day.replace(/ \d\d\.\d\d$/, "")}, seharian` : day;
        what.append(
          el("strong", { textContent: e.title }),
          el("span", { textContent: e.location ? `${when} · ${e.location}` : when }),
        );
        li.append(what);
        return li;
      }),
    );
    $("calendar-empty").hidden = events.length > 0;
  } catch (err) {
    $("calendar-events").replaceChildren();
    $("calendar-empty").hidden = true;
    setStatus($("calendar-status"), mailError(err), true);
  }
}

function stopCalendarPoll() {
  clearInterval(calendarPoll);
  calendarPoll = null;
}

$("calendar-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const clientId = $("calendar-client-id").value.trim();
  if (!clientId) {
    $("calendar-client-id").focus();
    return setStatus($("calendar-connect-status"), "Isi Client ID dulu.", true);
  }
  $("calendar-connect").disabled = true;
  try {
    const secret = $("calendar-client-secret").value.trim();
    await api("/api/calendar/client", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client_id: clientId, client_secret: secret || null }),
    });
    $("calendar-client-secret").value = "";
    ({ auth_url: calendarAuthUrl } = await api("/api/calendar/connect", { method: "POST" }));
    $("calendar-copy-link").hidden = false;
    setStatus($("calendar-connect-status"), "Selesaikan login di browser yang terbuka…");
    stopCalendarPoll();
    calendarPoll = setInterval(async () => {
      const status = await loadCalendar().catch(() => null);
      const login = status?.login?.state;
      if (login === "waiting") return;
      stopCalendarPoll();
      $("calendar-connect").disabled = false;
      $("calendar-copy-link").hidden = true;
      if (status?.connected) setStatus($("calendar-status"), "Google Calendar tersambung!");
      else setStatus($("calendar-connect-status"), status?.login?.error || "Login tidak selesai. Coba lagi.", true);
    }, 2000);
  } catch (err) {
    $("calendar-connect").disabled = false;
    setStatus($("calendar-connect-status"), mailError(err), true);
  }
});
$("calendar-copy-link").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(calendarAuthUrl);
    setStatus($("calendar-connect-status"), "Link login disalin. Tempel di browser kalau tidak terbuka sendiri.");
  } catch {
    setStatus($("calendar-connect-status"), "Link tidak bisa disalin.", true);
  }
});
$("calendar-remind").addEventListener("change", async (e) => {
  try {
    await api("/api/calendar/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ remind_minutes: Number(e.target.value) }),
    });
    setStatus($("calendar-status"), Number(e.target.value) ? "Tersimpan." : "Yuna tidak akan mengingatkan sebelum acara.");
  } catch (err) {
    setStatus($("calendar-status"), mailError(err), true);
  }
});
$("calendar-disconnect").addEventListener("click", async () => {
  $("calendar-disconnect").disabled = true;
  try {
    await api("/api/calendar/disconnect", { method: "POST" });
    await loadCalendar();
    setStatus($("calendar-connect-status"), "Google Calendar diputuskan dan izinnya dicabut.");
  } catch (err) {
    setStatus($("calendar-status"), mailError(err), true);
  } finally {
    $("calendar-disconnect").disabled = false;
  }
});
$("calendar-retry").addEventListener("click", loadCalendar);
addEventListener("focus", () => calendarPoll || loadCalendar());

// ------------------------------------------------------------------ email
/** Email terjadwal (backend: /api/mail). Draf dari chat juga muncul di sini untuk disetujui. */
let emails = [];
let mailAccountReady = false;
let editingEmail = null; // id email yang sedang diubah di form
const STATUS_TEXT = {
  draft: "Draf",
  scheduled: "Terjadwal",
  sending: "Mengirim…",
  sent: "Terkirim",
  failed: "Gagal",
  missed: "Terlewat",
};
const mailError = (err) => (err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message);
const toLocalInput = (iso) => {
  const d = new Date(iso);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
};

async function loadMail() {
  let account, list;
  try {
    [account, list] = await Promise.all([api("/api/mail/account"), api("/api/mail/emails")]);
  } catch {
    $("mail-offline").hidden = false;
    $("mail-panel").hidden = true;
    return;
  }
  $("mail-offline").hidden = true;
  $("mail-panel").hidden = false;
  if (document.activeElement !== $("mail-address")) $("mail-address").value = account.address;
  if (document.activeElement !== $("mail-from-name")) $("mail-from-name").value = account.from_name;
  $("mail-password").placeholder = account.password_set ? "Tersimpan (isi untuk mengganti)" : "xxxx xxxx xxxx xxxx";
  $("inbox-briefing").checked = account.inbox_briefing;
  $("inbox-notify").checked = account.inbox_notify;
  mailAccountReady = list.account_ready;
  emails = list.emails;
  renderEmails();
}

function renderEmails() {
  const el = (tag, props) => Object.assign(document.createElement(tag), props);
  $("mail-list").replaceChildren(
    ...emails.map((m) => {
      const li = el("li");
      const head = el("div", { className: "head" });
      const what = el("div", { className: "what" });
      const when = m.status === "sent" && m.sent_at ? `terkirim ${whenText(m.sent_at).toLowerCase()}` : whenText(m.send_at);
      what.append(el("strong", { textContent: m.subject }), el("span", { textContent: `Ke ${m.to.join(", ")} · ${when}` }));
      head.append(what, el("span", { className: `badge ${m.status}`, textContent: STATUS_TEXT[m.status] ?? m.status }));
      li.append(head);
      if (m.error) li.append(el("p", { className: "error", textContent: m.error }));
      const details = el("details");
      details.append(el("summary", { textContent: "Lihat isi" }), el("pre", { textContent: m.body }));
      li.append(details);

      const buttons = el("div", { className: "buttons" });
      const button = (text, label, run, extra = "") => {
        const b = el("button", { type: "button", className: `link ${extra}`.trim(), textContent: text });
        b.setAttribute("aria-label", `${label}: ${m.subject}`);
        b.addEventListener("click", async () => {
          b.disabled = true;
          try {
            await run();
          } catch (err) {
            setStatus($("mail-list-status"), mailError(err), true);
          } finally {
            b.disabled = false;
          }
        });
        buttons.append(b);
      };
      const replace = (updated) => {
        emails = emails.map((x) => (x.id === updated.id ? updated : x));
        renderEmails();
      };
      if (m.status === "draft")
        button("Setujui & jadwalkan", "Jadwalkan email", async () => {
          replace(await api(`/api/mail/emails/${m.id}/approve`, { method: "POST" }));
          setStatus($("mail-list-status"), `"${m.subject}" akan dikirim ${whenText(m.send_at).toLowerCase()}.`);
        });
      if (m.status === "scheduled")
        button("Batalkan jadwal", "Batalkan jadwal email", async () => {
          replace(await api(`/api/mail/emails/${m.id}/unapprove`, { method: "POST" }));
          setStatus($("mail-list-status"), `"${m.subject}" tidak jadi dikirim (disimpan sebagai draf).`);
        });
      if (!["sending", "sent"].includes(m.status))
        button("Ubah", "Ubah email", async () => startEditEmail(m));
      if (m.status !== "sending")
        button("Hapus", "Hapus email", async () => {
          await api(`/api/mail/emails/${m.id}`, { method: "DELETE" });
          emails = emails.filter((x) => x.id !== m.id);
          if (editingEmail === m.id) resetMailForm();
          renderEmails();
          setStatus($("mail-list-status"), `"${m.subject}" dihapus.`);
        }, "remove");
      li.append(buttons);
      return li;
    }),
  );
  $("mail-empty").hidden = emails.length > 0;
}

function startEditEmail(m) {
  editingEmail = m.id;
  $("mail-form-title").textContent = "Ubah email";
  $("mail-to").value = m.to.join(", ");
  $("mail-subject").value = m.subject;
  $("mail-body").value = m.body;
  const sendAt = new Date(m.send_at);
  $("mail-send-at").value = sendAt > new Date() ? toLocalInput(m.send_at) : defaultDue();
  $("mail-cancel-edit").hidden = false;
  $("mail-form").scrollIntoView({ behavior: "smooth", block: "start" });
  $("mail-to").focus({ preventScroll: true });
}

function resetMailForm() {
  editingEmail = null;
  $("mail-form-title").textContent = "Tulis email baru";
  for (const id of ["mail-to", "mail-subject", "mail-body"]) $(id).value = "";
  $("mail-send-at").value = defaultDue();
  $("mail-cancel-edit").hidden = true;
}
$("mail-send-at").value = defaultDue();
$("mail-cancel-edit").addEventListener("click", resetMailForm);

async function saveEmail(schedule) {
  const to = $("mail-to").value.split(/[,;\s]+/).filter(Boolean);
  const subject = $("mail-subject").value.trim();
  const body = $("mail-body").value.trim();
  const sendAt = new Date($("mail-send-at").value);
  const problem = !to.length
    ? ["mail-to", "Isi alamat email tujuan."]
    : !subject
      ? ["mail-subject", "Isi subjeknya."]
      : !body
        ? ["mail-body", "Isi email-nya masih kosong."]
        : Number.isNaN(sendAt.getTime()) || sendAt <= new Date()
          ? ["mail-send-at", "Pilih waktu kirim yang belum lewat."]
          : null;
  if (problem) {
    $(problem[0]).focus();
    return setStatus($("mail-status"), problem[1], true);
  }
  if (schedule && !mailAccountReady)
    return setStatus($("mail-status"), "Isi dan simpan akun pengirim dulu, atau simpan sebagai draf.", true);
  for (const id of ["mail-schedule", "mail-draft"]) $(id).disabled = true;
  const json = (payload) => ({
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  try {
    const fields = { to, subject, body, send_at: sendAt.toISOString() };
    let saved = editingEmail
      ? await api(`/api/mail/emails/${editingEmail}`, { method: "PATCH", ...json(fields) })
      : await api("/api/mail/emails", { method: "POST", ...json({ ...fields, approve: schedule }) });
    if (editingEmail) {
      const path = `/api/mail/emails/${saved.id}/${schedule ? "approve" : "unapprove"}`;
      if (schedule || saved.status === "scheduled") saved = await api(path, { method: "POST" });
    }
    emails = [...emails.filter((x) => x.id !== saved.id), saved].sort((a, b) => new Date(a.send_at) - new Date(b.send_at));
    renderEmails();
    resetMailForm();
    setStatus(
      $("mail-status"),
      saved.status === "scheduled"
        ? `Siap! Email akan dikirim ${whenText(saved.send_at).toLowerCase()}.`
        : "Tersimpan sebagai draf. Belum akan dikirim.",
    );
  } catch (err) {
    setStatus($("mail-status"), mailError(err), true);
  } finally {
    for (const id of ["mail-schedule", "mail-draft"]) $(id).disabled = false;
  }
}
$("mail-form").addEventListener("submit", (e) => {
  e.preventDefault();
  saveEmail(true);
});
$("mail-draft").addEventListener("click", () => saveEmail(false));

$("mail-account-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("mail-account-save").disabled = true;
  const patch = { address: $("mail-address").value.trim(), from_name: $("mail-from-name").value };
  if ($("mail-password").value.trim()) patch.app_password = $("mail-password").value;
  try {
    const account = await api("/api/mail/account", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    $("mail-password").value = "";
    $("mail-password").placeholder = account.password_set ? "Tersimpan (isi untuk mengganti)" : "xxxx xxxx xxxx xxxx";
    mailAccountReady = Boolean(account.address && account.password_set);
    setStatus(
      $("mail-account-status"),
      mailAccountReady ? "Tersimpan. Coba \"Kirim email uji\" untuk memastikan login-nya benar." : "Tersimpan. App Password belum diisi.",
    );
  } catch (err) {
    setStatus($("mail-account-status"), mailError(err), true);
  } finally {
    $("mail-account-save").disabled = false;
  }
});
$("mail-test").addEventListener("click", async () => {
  $("mail-test").disabled = true;
  setStatus($("mail-account-status"), "Mengirim email uji…");
  try {
    const { sent_to: to } = await api("/api/mail/account/test", { method: "POST" });
    setStatus($("mail-account-status"), `Email uji terkirim ke ${to}. Cek kotak masuknya.`);
  } catch (err) {
    setStatus($("mail-account-status"), mailError(err), true);
  } finally {
    $("mail-test").disabled = false;
  }
});
$("inbox-briefing").addEventListener("change", async (e) => {
  try {
    await api("/api/mail/account", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ inbox_briefing: e.target.checked }),
    });
    setStatus($("inbox-status"), e.target.checked ? "Email baru akan disebut di briefing pagi." : "Briefing pagi tidak menyebut email.");
  } catch (err) {
    e.target.checked = !e.target.checked;
    setStatus($("inbox-status"), mailError(err), true);
  }
});
$("inbox-notify").addEventListener("change", async (e) => {
  try {
    await api("/api/mail/account", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ inbox_notify: e.target.checked }),
    });
    setStatus(
      $("inbox-status"),
      e.target.checked ? "Yuna akan mengabari email penting yang masuk mulai sekarang." : "Yuna tidak akan mengabari email baru.",
    );
  } catch (err) {
    e.target.checked = !e.target.checked;
    setStatus($("inbox-status"), mailError(err), true);
  }
});
$("inbox-check").addEventListener("click", async () => {
  const el = (tag, props) => Object.assign(document.createElement(tag), props);
  if (!mailAccountReady) return setStatus($("inbox-status"), "Isi dan simpan akun Gmail dulu.", true);
  $("inbox-check").disabled = true;
  setStatus($("inbox-status"), "Membuka kotak masuk…");
  try {
    const { emails: found } = await api("/api/mail/inbox?days=2");
    $("inbox-list").replaceChildren(
      ...found.map((m) => {
        const li = el("li");
        const head = el("div", { className: "head" });
        const what = el("div", { className: "what" });
        what.append(
          el("strong", { textContent: m.subject }),
          el("span", { textContent: `${m.from_name || m.from}${m.date ? ` · ${whenText(m.date)}` : ""}` }),
        );
        head.append(what);
        if (m.important) head.append(el("span", { className: "badge", textContent: "Penting" }));
        li.append(head);
        if (m.snippet) li.append(el("p", { className: "snippet", textContent: m.snippet }));
        return li;
      }),
    );
    setStatus($("inbox-status"), found.length ? `${found.length} email belum dibaca sejak kemarin.` : "Tidak ada email baru sejak kemarin.");
  } catch (err) {
    setStatus($("inbox-status"), mailError(err), true);
  } finally {
    $("inbox-check").disabled = false;
  }
});
$("mail-retry").addEventListener("click", loadMail);
addEventListener("focus", loadMail);
setInterval(() => document.visibilityState === "visible" && !editingEmail && loadMail(), 30_000);

// ------------------------------------------------------------------ memori
/** Nama panggilan + ingatan jangka panjang Yuna (backend: /api/profile). */
let facts = [];
const SOURCE_TEXT = { chat: "dari chat", auto: "dicatat otomatis", manual: "ditulis sendiri" };
const errorText = (err) => (err.message === "offline" ? "Backend tidak bisa dihubungi." : err.message);

async function loadMemory() {
  let profile;
  try {
    profile = await api("/api/profile");
  } catch {
    $("memory-offline").hidden = false;
    $("memory-panel").hidden = true;
    return;
  }
  $("memory-offline").hidden = true;
  $("memory-panel").hidden = false;
  if (document.activeElement !== $("user-name")) $("user-name").value = profile.name;
  $("auto-learn").checked = profile.auto_learn;
  if (profile.name) localStorage.setItem("yuna_user_name", profile.name);
  for (const [id, key] of [["briefing-city", "city"], ["briefing-topic", "news_topic"]])
    if (document.activeElement !== $(id)) $(id).value = profile[key];
  facts = profile.facts;
  renderFacts();
}

function renderFacts() {
  const el = (tag, props) => Object.assign(document.createElement(tag), props);
  // Baris yang sedang diedit jangan ditimpa saat daftar dimuat ulang
  if ($("fact-list").querySelector("input")) return;
  $("fact-list").replaceChildren(
    ...facts.map((fact) => {
      const li = el("li");
      const text = el("div", { className: "fact" });
      text.append(fact.text, el("small", { textContent: SOURCE_TEXT[fact.source] ?? "" }));
      const editBtn = el("button", { type: "button", className: "link", textContent: "Ubah" });
      const removeBtn = el("button", { type: "button", className: "link remove", textContent: "Hapus" });
      editBtn.setAttribute("aria-label", `Ubah ingatan: ${fact.text}`);
      removeBtn.setAttribute("aria-label", `Hapus ingatan: ${fact.text}`);

      editBtn.addEventListener("click", () => {
        const input = el("input", { value: fact.text, maxLength: 300 });
        input.setAttribute("aria-label", "Ubah ingatan");
        const save = el("button", { type: "button", className: "link", textContent: "Simpan" });
        const cancel = el("button", { type: "button", className: "link", textContent: "Batal" });
        const finish = () => {
          li.remove();
          renderFacts();
        };
        save.addEventListener("click", async () => {
          try {
            const updated = await api(`/api/profile/facts/${fact.id}`, {
              method: "PUT",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ text: input.value }),
            });
            facts = facts.map((f) => (f.id === fact.id ? updated : f));
            input.remove();
            finish();
            setStatus($("fact-list-status"), "Ingatan diperbarui.");
          } catch (err) {
            setStatus($("fact-list-status"), errorText(err), true);
          }
        });
        cancel.addEventListener("click", () => {
          input.remove();
          finish();
        });
        input.addEventListener("keydown", (e) => {
          if (e.key === "Enter") save.click();
          if (e.key === "Escape") cancel.click();
        });
        li.replaceChildren(input, save, cancel);
        input.focus();
      });

      removeBtn.addEventListener("click", async () => {
        removeBtn.disabled = true;
        try {
          await api(`/api/profile/facts/${fact.id}`, { method: "DELETE" });
          facts = facts.filter((f) => f.id !== fact.id);
          renderFacts();
          setStatus($("fact-list-status"), `Yuna sudah melupakan: ${fact.text}`);
        } catch (err) {
          removeBtn.disabled = false;
          setStatus($("fact-list-status"), errorText(err), true);
        }
      });
      li.append(text, editBtn, removeBtn);
      return li;
    }),
  );
  $("fact-empty").hidden = facts.length > 0;
}

$("name-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("name-save").disabled = true;
  try {
    const profile = await api("/api/profile", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: $("user-name").value }),
    });
    $("user-name").value = profile.name;
    localStorage.setItem("yuna_user_name", profile.name);
    setStatus($("name-status"), `Tersimpan. Yuna sekarang memanggilmu ${profile.name}.`);
  } catch (err) {
    setStatus($("name-status"), errorText(err), true);
  } finally {
    $("name-save").disabled = false;
  }
});

// ------------------------------------------------------------------ briefing pagi
$("briefing-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("briefing-save").disabled = true;
  try {
    const profile = await api("/api/profile", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ city: $("briefing-city").value, news_topic: $("briefing-topic").value }),
    });
    $("briefing-city").value = profile.city;
    $("briefing-topic").value = profile.news_topic;
    setStatus($("briefing-status"), "Tersimpan.");
  } catch (err) {
    setStatus($("briefing-status"), errorText(err), true);
  } finally {
    $("briefing-save").disabled = false;
  }
});
$("briefing-now").addEventListener("click", () => {
  if (!tauri) return setStatus($("briefing-status"), "Hanya bisa dari aplikasi Yuna Desktop.", true);
  tauri.emit("briefing-now");
  setStatus($("briefing-status"), "Yuna sedang menyiapkan briefing…");
});

$("auto-learn").addEventListener("change", async (e) => {
  try {
    await api("/api/profile", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ auto_learn: e.target.checked }),
    });
  } catch (err) {
    e.target.checked = !e.target.checked;
    setStatus($("fact-list-status"), errorText(err), true);
  }
});

$("fact-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("fact-text").value.trim();
  if (!text) return $("fact-text").focus();
  $("fact-save").disabled = true;
  try {
    const fact = await api("/api/profile/facts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    facts = [...facts, fact];
    renderFacts();
    $("fact-text").value = "";
    setStatus($("fact-list-status"), "Yuna akan mengingatnya.");
  } catch (err) {
    setStatus($("fact-list-status"), errorText(err), true);
  } finally {
    $("fact-save").disabled = false;
  }
});
$("memory-retry").addEventListener("click", loadMemory);
// Ingatan bisa bertambah lewat chat selagi jendela ini terbuka
addEventListener("focus", loadMemory);

// ------------------------------------------------------------------ menu bagian
// Tandai bagian yang sedang terlihat di menu atas
const tabs = [...document.querySelectorAll(".tabs a")];
const markTab = () => {
  const y = innerHeight * 0.35;
  let active = tabs[0];
  for (const tab of tabs) if (document.querySelector(tab.hash).getBoundingClientRect().top <= y) active = tab;
  if (innerHeight + scrollY >= document.documentElement.scrollHeight - 2) active = tabs.at(-1); // mentok bawah
  for (const tab of tabs) tab.setAttribute("aria-current", String(tab === active));
};
addEventListener("scroll", markTab, { passive: true });
addEventListener("resize", markTab);
markTab();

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
// Mulai ulang backend: tunggu kabar dari sisi Rust ("starting" lalu "ready" atau pesan error),
// dan tampilkan jelas kapan selesai.
const RESTART_LIMIT = 75; // detik; sisi Rust menyerah setelah ±65 detik
const restartBtn = $("restart");
const restartBox = $("restart-status");
let restarting = null; // { started, tick, guard } selama proses berjalan

const restartSecs = () => Math.max(1, Math.round((performance.now() - restarting.started) / 1000));

function showRestart(kind, text) {
  restartBox.hidden = false;
  restartBox.dataset.kind = kind; // busy | done | error
  restartBox.querySelector("p").textContent = text;
}

function finishRestart(kind, text) {
  if (!restarting) return;
  clearInterval(restarting.tick);
  clearTimeout(restarting.guard);
  restarting = null;
  restartBtn.disabled = false;
  restartBtn.textContent = "Mulai ulang backend";
  showRestart(kind, text);
}

tauri?.listen("backend", ({ payload }) => {
  if (!restarting || payload === "starting") return;
  if (payload === "ready") {
    const time = new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });
    finishRestart("done", `Selesai! Backend sudah menyala lagi dan siap dipakai (${restartSecs()} detik, pukul ${time}).`);
    loadSettings();
    loadAvatars();
    loadReminders();
    loadMemory();
    loadMail();
    loadCalendar();
    loadTelegram();
  } else finishRestart("error", `Backend gagal dinyalakan lagi: ${payload}`);
});

restartBtn.addEventListener("click", async () => {
  if (!tauri) return showRestart("error", "Mulai ulang backend hanya bisa dari aplikasi desktop Yuna.");
  restarting = { started: performance.now() };
  restartBtn.disabled = true;
  restartBtn.textContent = "Memulai ulang…";
  const tick = () =>
    showRestart("busy", `Sedang memulai ulang backend… ${restartSecs()} detik. Tunggu sampai muncul tulisan "Selesai".`);
  tick();
  restarting.tick = setInterval(tick, 1000);
  restarting.guard = setTimeout(
    () => finishRestart("error", `Backend belum juga siap setelah ${RESTART_LIMIT} detik. Coba lagi, atau cek backend.log.`),
    RESTART_LIMIT * 1000,
  );
  try {
    await call("restart_backend");
  } catch (err) {
    finishRestart("error", `Gagal memulai ulang backend: ${err}`);
  }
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
    $("ai-panels").hidden = true;
    form.hidden = true;
    $("persona-form").hidden = true;
    return;
  }
  $("offline").hidden = true;
  $("ai-panels").hidden = false;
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
loadAvatars();
loadReminders();
loadMemory();
loadMail();
loadCalendar();
loadTelegram();

/**
 * Yuna di desktop. Jendela transparan seukuran layar (di atas taskbar) yang tembus
 * klik, kecuali saat kursor ada di atas Yuna atau gelembung chat.
 *
 *  - jalan-jalan di atas taskbar, berhenti, menghadap kamu lagi
 *  - kepala & mata mengikuti kursor; melambai saat didekati
 *  - bisa di-drag (menggantung), dilepas → jatuh & mendarat
 *  - klik → gelembung chat; jawaban dibacakan dengan lip sync
 *  - Ctrl+Shift+Space dari mana pun → bergegas ke kursor, chat langsung terbuka
 *  - tahan Ctrl+Alt → Yuna mendengarkan, dilepas → ucapanmu dikirim
 *  - "lihat layarku" → backend mengambil screenshot (Yuna sendiri tidak ikut terekam)
 *  - pengingat ("ingatkan aku meeting jam 3") → Yuna datang ke kursor, melambai, dan mengucapkannya
 *  - saat idle: duduk di atas jendela aktif atau di lantai, tertidur saat malam / PC lama tidak
 *    dipakai, bergoyang saat Spotify / Apple Music memutar lagu
 *  - wake word (kalau dinyalakan): "Yuna" → datang dan mendengarkan; "Yuna, buka notepad" → langsung dikerjakan
 *  - briefing pagi: pertama kali PC dipakai pagi hari, Yuna membacakan cuaca, jadwal, dan berita
 */
import "@fontsource/onest/400.css";
import "@fontsource/onest/500.css";
import "@fontsource/onest/800.css";
import "./style.css";
import { createAvatar } from "./avatar.js";
import { createBrain, isSleepy } from "./brain.js";
import { createChat } from "./chat.js";
import { API_BASE, getBriefing, getProfile, sessionId, userName, warmUpSpeech } from "./api.js";
import { createDesktop } from "./desktop.js";
import { DEFAULT_PREFS, loadPrefs, modelSource } from "./prefs.js";
import { createRecorder } from "./recorder.js";
import { eventLine, startCalendarNotices } from "./calendar.js";
import { inboxLine, mailLine, startInboxNotices, startMailNotices } from "./mail.js";
import { reminderLine, startReminders } from "./reminders.js";
import { createSubtitle } from "./subtitle.js";
import { createVoice } from "./voice.js";
import { createWakeWord } from "./wake.js";

const container = document.getElementById("yuna");
const desktop = await createDesktop();
/**
 * Model kustom dilayani backend. Saat Yuna baru menyala backend sering belum siap, jadi
 * dia tampil dulu dengan model bawaan lalu berganti begitu backend "ready" (lihat onBackend).
 */
const DEFAULT_MODEL = modelSource(DEFAULT_PREFS, API_BASE);
const firstSource = modelSource(loadPrefs(), API_BASE);
const backendUp = firstSource.custom && (await desktop.backendStatus().catch(() => "")) === "ready";
const firstModel = firstSource.custom && !backendUp ? DEFAULT_MODEL : firstSource;
const avatar = createAvatar(container, firstModel.url);
avatar.setStyle(firstModel.kind);
/** Model kustom gagal dimuat (mis. sudah dihapus): kembali ke model bawaan. */
const avatarReady = avatar.ready.catch((err) => {
  if (!firstModel.custom) throw err;
  console.error("Model kustom gagal dimuat, memakai model bawaan:", err);
  avatar.setStyle(DEFAULT_MODEL.kind);
  return avatar.setModel(DEFAULT_MODEL.url);
});
const voice = createVoice();
const brain = createBrain({ width: innerWidth });
const subtitle = createSubtitle({ voice });
const recorder = createRecorder();
const chat = createChat({
  voice,
  avatar,
  subtitle,
  recorder,
  onOpenChange: (open) => {
    brain.setBusy(open);
    if (open) touched();
  },
  onSending: (sending) => desktop.hideFromCapture(sending),
  onCancelHandsFree: () => wake.cancelCommand(),
});

// ------------------------------------------------------------------ wake word "Yuna"
/**
 * Tidak mendengarkan selama Yuna bicara (supaya tidak mendengar dirinya sendiri), sedang
 * menjawab / mendengarkan lewat Ctrl+Alt, dipegang, atau sedang kenalan.
 */
const wake = createWakeWord({
  paused: () => voice.speaking || chat.busy || recorder.recording || pointer.down || chat.naming,
  onWake(command) {
    touched();
    if (brain.comeTo(desktop.cursor.x)) avatar.setExpression("surprised", 0.8, 0.7);
    else avatar.setExpression("happy", 2);
    avatar.wave(1.2);
    if (command) chat.sendHeard(command);
    else chat.listenHandsFree(wake.captureCommand());
  },
});

let backendReady = false;
let wakeFailed = false;
function applyWake() {
  const on = prefs.wake && backendReady; // potongan suara diperiksa backend
  if (on === wake.on) return;
  wake.set(on).then(
    () => {
      wakeFailed = false;
      if (on) warmUpSpeech(true);
    },
    (err) => {
      console.warn("wake word:", err);
      if (wakeFailed) return;
      wakeFailed = true;
      chat.peek(`Aku nggak bisa pakai mikrofonnya buat dengerin namaku, ${userName()}. Cek izin mikrofon di Windows ya.`, 7000);
    },
  );
}

// ------------------------------------------------------------------ preferensi (dari Pengaturan)
/** Setengah badan: Yuna berdiri di tepi bawah layar seperti VTuber, tidak jalan-jalan sendiri. */
let prefs = loadPrefs();
function applyPrefs(next = prefs) {
  prefs = next;
  const half = prefs.framing === "half";
  brain.setRoam(prefs.roam && !half);
  brain.setGrounded(half);
  brain.setSpeed(prefs.speed);
  brain.setActivities({ perch: prefs.perch, sit: prefs.perch, sleep: prefs.sleep, dance: prefs.dance });
  avatar.setAngle(prefs.angle);
  avatar.setView({ framing: prefs.framing, scale: prefs.scale, maxHeight: innerHeight });
  container.style.width = `${avatar.width}px`;
  container.style.height = `${avatar.height}px`;
  if (avatar.loaded) applyModel();
  applyWake();
}

let modelBackendReady = backendUp;
function applyModel() {
  const source = modelSource(prefs, API_BASE);
  if (source.custom && !modelBackendReady) return; // menunggu backend, lihat onBackend
  avatar.setStyle(source.kind);
  avatar.setModel(source.url).catch((err) => {
    console.error("Model gagal dimuat:", err);
    if (!source.custom) return;
    avatar.setStyle(DEFAULT_MODEL.kind);
    avatar.setModel(DEFAULT_MODEL.url).catch(() => {});
    chat.peek("Model kustomnya gagal dimuat, aku pakai baju bawaan dulu ya.", 6000);
  });
}
applyPrefs();
desktop.on("prefs", applyPrefs);
addEventListener("storage", (e) => e.key === "yuna_desktop_prefs" && applyPrefs(loadPrefs())); // dev di browser

addEventListener("resize", () => {
  brain.setWidth(innerWidth);
  brain.setHeight(innerHeight);
  applyPrefs(); // ukuran maksimum ikut tinggi layar
});
brain.setWidth(innerWidth);
brain.setHeight(innerHeight);
if (import.meta.env.DEV) window.__yuna = { brain, avatar, chat, voice, subtitle, wake, readBriefing: () => readBriefing() }; // untuk debug di devtools

/** Posisi kanvas di layar: kaki Yuna di (brain.x, lantai - brain.y). */
const canvasLeft = () => brain.x - avatar.width / 2;
const canvasTop = () => innerHeight - avatar.height - brain.y;

// ------------------------------------------------------------------ interaksi
const pointer = { down: false, dragging: false, startX: 0, startY: 0, lastX: 0 };
let vx = 0;
let hovering = false;
let lastWave = -Infinity;
const pokes = [];

container.addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  container.setPointerCapture(e.pointerId);
  Object.assign(pointer, { down: true, dragging: false, startX: e.clientX, startY: e.clientY, lastX: e.clientX });
});

container.addEventListener("pointermove", (e) => {
  if (!pointer.down) return;
  if (!pointer.dragging && Math.hypot(e.clientX - pointer.startX, e.clientY - pointer.startY) > 6) {
    pointer.dragging = true;
    touched();
    brain.grabAt(pointer.startX, pointer.startY, innerHeight);
    avatar.setExpression("surprised", 60, 0.8);
    voice.stop();
  }
  if (pointer.dragging) {
    vx = (e.clientX - pointer.lastX) * 60;
    pointer.lastX = e.clientX;
    brain.dragTo(e.clientX, e.clientY, innerHeight);
  }
});

function endPointer(e) {
  if (!pointer.down) return;
  pointer.down = false;
  container.releasePointerCapture?.(e.pointerId);
  if (pointer.dragging) {
    pointer.dragging = false;
    brain.release();
    avatar.setExpression("happy", 1.2, 0.6);
    return;
  }
  onClick();
}
container.addEventListener("pointerup", endPointer);
container.addEventListener("pointercancel", endPointer);

function onClick() {
  touched();
  const now = performance.now();
  pokes.push(now);
  while (pokes.length && now - pokes[0] > 2000) pokes.shift();
  if (pokes.length >= 4) {
    pokes.length = 0;
    avatar.setExpression("angry", 2.5);
    chat.peek(`Ih, ${userName()}! Jangan colek-colek terus dong 😤`);
    return;
  }
  avatar.setExpression("happy", 2);
  if (!chat.open) {
    desktop.focus();
    chat.show();
  }
}

// ------------------------------------------------------------------ dipanggil (shortcut global)
let summonedAt = 0;

/** Ctrl+Shift+Space: bergegas ke kursor dan gelembung chat terbuka untuk mengetik. */
function summon() {
  // Tombol yang ditahan bisa mengirim "pressed" berulang
  if (performance.now() - summonedAt < 500 || pointer.down) return;
  summonedAt = performance.now();
  touched();
  if (brain.comeTo(desktop.cursor.x)) avatar.setExpression("surprised", 0.8, 0.7);
  else avatar.setExpression("happy", 2);
  voice.stop();
  desktop.focus();
  chat.show();
}
desktop.on("summon", summon);

// ------------------------------------------------------------------ tahan Ctrl+Alt untuk bicara
/**
 * Rekaman dimulai tepat saat Ctrl+Alt ditekan supaya kata pertama ("putar ...") tidak terpotong.
 * Yuna baru terlihat mendengarkan setelah TALK_CONFIRM_MS: Ctrl+Alt sering jadi awal shortcut lain
 * (Ctrl+Alt+Del, Ctrl+Alt+T), dan kalau tombol lain ikut ditekan, Rust mengirim "talk-cancel".
 * Fokus tetap di aplikasimu; jawaban muncul sebagai subtitle.
 */
const TALK_CONFIRM_MS = 150;
let talkTimer = null;
let talkTake = false; // rekaman ini dimulai oleh Ctrl+Alt (bukan tombol mic)

function stopTalkTimer() {
  const pending = Boolean(talkTimer);
  clearTimeout(talkTimer);
  talkTimer = null;
  return pending;
}

desktop.on("talk-start", () => {
  if (pointer.down || talkTimer) return;
  talkTake = !chat.listening && !recorder.recording;
  if (talkTake) recorder.start().catch(() => {}); // error mic dilaporkan oleh chat.listen()
  talkTimer = setTimeout(() => {
    talkTimer = null;
    if (!chat.listen()) {
      if (talkTake) recorder.cancel(); // Yuna sedang sibuk menjawab
      return;
    }
    if (brain.comeTo(desktop.cursor.x)) avatar.setExpression("surprised", 0.8, 0.7);
  }, TALK_CONFIRM_MS);
});
desktop.on("talk-end", () => {
  if (stopTalkTimer()) {
    if (talkTake) recorder.cancel(); // dilepas terlalu cepat: bukan bicara
  } else if (chat.listening === "on") chat.finishListening();
});
desktop.on("talk-cancel", () => {
  if (stopTalkTimer()) {
    if (talkTake) recorder.cancel();
  } else if (chat.listening === "on") chat.cancelListening();
});

// ------------------------------------------------------------------ pengingat & briefing
/**
 * Pengingat dan briefing diucapkan satu per satu, tidak menyela Yuna yang sedang menjawab,
 * mendengar, atau dipegang. Isi antrean = kalimat yang akan diucapkan.
 */
const reminderQueue = [];
let announcing = false;

async function nextReminder() {
  if (announcing || !reminderQueue.length) return;
  if (chat.busy || pointer.down) {
    setTimeout(nextReminder, 1000);
    return;
  }
  announcing = true;
  const line = reminderQueue.shift();
  if (brain.comeTo(desktop.cursor.x)) avatar.setExpression("surprised", 0.8, 0.7);
  avatar.wave(2.5);
  avatar.setExpression("happy", 4);
  try {
    await chat.announce(line);
  } finally {
    announcing = false;
    if (reminderQueue.length) setTimeout(nextReminder, 1500);
  }
}

let stopReminders = null;
let stopMailNotices = null;
let stopCalendarNotices = null;
let stopInboxNotices = null;
function watchReminders() {
  stopReminders ??= startReminders(API_BASE, (reminder) => {
    reminderQueue.push(reminderLine(reminder, userName()));
    nextReminder();
  });
  stopMailNotices ??= startMailNotices(API_BASE, (email) => {
    reminderQueue.push(mailLine(email, userName()));
    nextReminder();
  });
  stopCalendarNotices ??= startCalendarNotices(API_BASE, (event) => {
    reminderQueue.push(eventLine(event, userName()));
    nextReminder();
  });
  stopInboxNotices ??= startInboxNotices(API_BASE, sessionId, (emails) => {
    reminderQueue.push(inboxLine(emails, userName()));
    nextReminder();
  });
}

/**
 * Briefing pagi: sekali sehari, saat PC pertama kali dipakai antara 05.00 dan 12.00 (termasuk
 * saat Yuna baru menyala bersama Windows). Juga bisa diminta dari Pengaturan ("Bacakan sekarang").
 */
const BRIEFING_KEY = "yuna_briefing_date";
const BRIEFING_RETRY_MS = 10 * 60_000;
let briefingBusy = false;
let briefingRetryAt = 0;

async function readBriefing() {
  if (briefingBusy) return false;
  briefingBusy = true;
  try {
    const { text } = await getBriefing();
    reminderQueue.push(text);
    nextReminder();
    return true;
  } catch (err) {
    console.warn("briefing:", err);
    return false;
  } finally {
    briefingBusy = false;
  }
}

async function maybeBrief(idleSecs) {
  const now = new Date();
  const today = now.toDateString();
  if (!prefs.briefing || !backendReady || chat.naming || idleSecs > 30) return; // kamu belum ada di depan PC
  if (now.getHours() < 5 || now.getHours() >= 12 || localStorage.getItem(BRIEFING_KEY) === today) return;
  if (briefingBusy || performance.now() < briefingRetryAt) return;
  if (await readBriefing()) localStorage.setItem(BRIEFING_KEY, today);
  else briefingRetryAt = performance.now() + BRIEFING_RETRY_MS;
}
desktop.on("briefing-now", () => readBriefing());

// ------------------------------------------------------------------ kegiatan saat idle
/**
 * Tiap SENSE_MS: jendela aktif (tempat duduk), jendela yang sedang diduduki, lama PC tidak
 * disentuh, dan musik. Malam hari Yuna tertidur kalau beberapa menit tidak diajak main;
 * diklik, dipanggil, atau chat dibuka → bangun.
 */
const SENSE_MS = 1000;
let lastTouch = performance.now();
let sleptAt = 0;
const zzz = document.getElementById("zzz");

function touched() {
  lastTouch = performance.now();
  brain.wake();
}

// Kehadiran untuk notifikasi Telegram: tanpa kabar ±90 detik = Yuna Desktop tidak menyala
let presenceAt = 0;
function reportPresence(idleSecs) {
  if (!backendReady || performance.now() - presenceAt < 30_000) return;
  presenceAt = performance.now();
  fetch(`${API_BASE}/api/telegram/presence`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idle_secs: Math.max(0, Math.round(idleSecs ?? 0)) }),
  }).catch(() => {});
}

async function sense() {
  try {
    const s = await desktop.surroundings(brain.perch?.id);
    const { seat, body } = avatar.body;
    brain.setBody(seat, body);
    const sleepy = isSleepy({
      hour: new Date().getHours(),
      idleSecs: s.idleSecs,
      quietSecs: (performance.now() - lastTouch) / 1000,
      music: s.music && prefs.dance,
    });
    const wasSleeping = brain.sleeping;
    brain.sense({ ledge: s.ledge, perchRect: s.perch, sleepy, music: s.music });
    maybeBrief(s.idleSecs);
    reportPresence(s.idleSecs);
    if (brain.sleeping && !wasSleeping) sleptAt = performance.now();
    // Bangun setelah tidur cukup lama: menguap dulu
    if (wasSleeping && !brain.sleeping && performance.now() - sleptAt > 5 * 60_000 && !chat.busy && !chat.visible) {
      avatar.setExpression("surprised", 1.2, 0.6);
      chat.peek(`Hoaam… eh, ${userName()}! Aku ketiduran 😴`, 4000);
    }
  } catch (err) {
    console.warn("surroundings:", err);
  } finally {
    setTimeout(sense, SENSE_MS);
  }
}

// ------------------------------------------------------------------ backend
/** Sapaan pertama menunggu backend siap; kalau gagal dinyalakan, Yuna bilang kenapa. */
let greeted = false;
async function onBackend(status) {
  if (status === "starting") return;
  if (status === "ready") {
    watchReminders();
    backendReady = true;
    applyWake();
    if (!modelBackendReady) {
      modelBackendReady = true;
      applyModel(); // model kustom baru bisa diambil sekarang
    }
    if (greeted) return;
    greeted = true;
    warmUpSpeech();
    avatar.wave(2);
    avatar.setExpression("happy", 3);
    // Pengguna baru: kenalan dulu (Yuna menanyakan nama panggilannya)
    const profile = await getProfile().catch(() => null);
    if (profile && !profile.name) {
      desktop.focus();
      chat.askName();
      return;
    }
    chat.peek(`Halo ${userName()}! Klik aku atau tekan Ctrl+Shift+Space kalau butuh sesuatu, tahan Ctrl+Alt buat ngomong ya ✨`, 6000);
    return;
  }
  avatar.setExpression("sad", 6);
  chat.peek(`Aduh, otakku belum nyala: ${status}`, 12000);
}

function overBubble(x, y) {
  if (!chat.visible) return false;
  const r = chat.el.getBoundingClientRect();
  return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
}

// ------------------------------------------------------------------ loop
let last = performance.now();
let prevLeft = canvasLeft();
let prevTop = canvasTop();

function frame(now) {
  const dt = Math.min((now - last) / 1000, 0.05);
  last = now;
  const t = now / 1000;

  if (brain.state !== "drag") vx *= 0.85;
  brain.update(dt);

  const left = canvasLeft();
  const top = canvasTop();
  container.style.transform = `translate(${left}px, ${top}px)`;

  const cx = desktop.cursor.x - left;
  const cy = desktop.cursor.y - top;
  const onScreen = desktop.cursor.x > -1e3;

  avatar.update(t, dt, {
    state: brain.state,
    facing: brain.facing,
    pace: brain.pace * brain.speed, // langkah kaki ikut kecepatan jalan
    vx,
    look: onScreen ? { x: cx, y: cy } : null,
    speaking: voice.speaking,
    visemes: voice.visemes(),
    moved: { dx: left - prevLeft, dy: top - prevTop },
    perched: Boolean(brain.perch),
    sleeping: brain.sleeping,
    groove: brain.music && prefs.dance,
  });
  zzz.hidden = !brain.sleeping;
  // "Zzz" di samping kepala: saat duduk di lantai kepalanya jauh lebih rendah
  if (brain.sleeping) zzz.style.transform = `translate(${brain.x + avatar.width * 0.12}px, ${top + avatar.height * (brain.perch ? 0.1 : 0.4)}px)`;
  prevLeft = left;
  prevTop = top;

  // Tembus klik kecuali di atas Yuna / gelembung (atau sedang di-drag)
  const overYuna = avatar.hitTest(cx, cy);
  desktop.setInteractive(pointer.down || overYuna || overBubble(desktop.cursor.x, desktop.cursor.y));
  container.classList.toggle("grab", overYuna);

  // Didekati kursor → melambai (paling sering tiap 25 detik)
  if (overYuna && !hovering && brain.state !== "drag" && t - lastWave > 25) {
    lastWave = t;
    avatar.wave(1.8);
    avatar.setExpression("happy", 2);
  }
  hovering = overYuna;

  if (chat.visible) chat.place(brain.x, top + avatar.height * 0.06, avatar.width / 2);
  subtitle.update(now);
  if (subtitle.visible) subtitle.place(brain.x, top + avatar.height * 0.9, avatar.width, avatar.height);
  requestAnimationFrame(frame);
}

avatarReady
  .then(() => {
    requestAnimationFrame(frame);
    sense();
    desktop.on("backend", onBackend);
    setTimeout(async () => {
      const status = await desktop.backendStatus().catch(() => "ready");
      if (status === "starting") chat.peek(`Bentar ya ${userName()}, aku lagi nyalain otakku dulu…`, 30000);
      else onBackend(status);
    }, 600);
  })
  .catch((err) => {
    console.error(err);
    document.body.dataset.error = `Model Yuna gagal dimuat: ${err.message}`;
  });

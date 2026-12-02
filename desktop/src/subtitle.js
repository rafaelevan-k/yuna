/**
 * Subtitle jawaban Yuna di bawah badannya (seperti subtitle video): huruf besar putih dengan
 * garis tepi hitam, muncul sambil "diketik" seiring suara Yuna. Tanpa suara, diketik dengan
 * kecepatan baca biasa. Baris kecil di atasnya menampilkan status ("Aku dengerin…") atau
 * ucapanmu yang terdengar.
 */
import { plainText, subtitleAt, subtitleSegments } from "./text.js";

const TYPE_RATE = 24; // huruf per detik saat tanpa suara
const HOLD_MS = 2600; // tetap tampil sebentar setelah selesai
const SPEECH_WAIT_MS = 20000; // suara tak kunjung datang → ketik tanpa suara

export function createSubtitle({ voice }) {
  const el = document.getElementById("subtitle");
  el.innerHTML = '<p class="note"></p><p class="line"></p>';
  const noteEl = el.querySelector(".note");
  const lineEl = el.querySelector(".line");

  // Baris yang sedang tampil
  let segs = [];
  let total = 0;
  let mode = ""; // "" | "timed" | "speech"
  let started = 0; // waktu mulai mengetik (mode timed)
  let sawAudio = false;
  let spoken = false; // suara selesai diputar sampai habis
  let doneAt = 0;
  let hold = HOLD_MS;
  let rendered = "";

  function show() {
    el.hidden = false;
    el.classList.remove("leaving");
  }

  function hide() {
    mode = "";
    segs = [];
    noteEl.textContent = "";
    lineEl.textContent = "";
    lineEl.classList.remove("thinking");
    rendered = "";
    el.hidden = true;
  }

  /**
   * Status singkat menggantikan baris yang tampil, mis. "Aku dengerin…" atau ucapanmu yang
   * terdengar. thinking = titik-titik bergerak di baris utama (Yuna sedang berpikir).
   */
  function note(text, { thinking = false } = {}) {
    show();
    mode = "";
    rendered = null;
    noteEl.textContent = text;
    lineEl.textContent = "";
    lineEl.classList.toggle("thinking", thinking);
  }

  /**
   * Tampilkan ucapan Yuna. speech = true: tunggu suaranya lalu ketik mengikuti suara
   * (panggil speechEnded setelah suara selesai). hold = lama tetap tampil setelah selesai (ms).
   */
  function say(text, { speech = false, hold: holdMs = HOLD_MS } = {}) {
    const clean = plainText(text);
    if (!clean) return hide();
    segs = subtitleSegments(clean);
    total = clean.length;
    mode = speech ? "speech" : "timed";
    started = performance.now();
    sawAudio = false;
    spoken = false;
    doneAt = 0;
    hold = holdMs;
    rendered = null;
    noteEl.textContent = "";
    show();
  }

  /** Suara selesai (ok) atau gagal/tidak ada (false → lanjut mengetik tanpa suara). */
  function speechEnded(ok) {
    if (mode !== "speech") return;
    if (ok) spoken = true;
    else toTimed();
  }

  function toTimed() {
    const n = progress(performance.now());
    mode = "timed";
    started = performance.now() - (n / TYPE_RATE) * 1000;
  }

  /** Berapa huruf sudah "diucapkan". */
  function progress(now) {
    if (mode === "timed") return ((now - started) / 1000) * TYPE_RATE;
    const p = voice.progress;
    if (p) {
      sawAudio = true;
      return p * total;
    }
    if (p === null && spoken) return total;
    if (p === null && sawAudio) return -1; // suara dihentikan di tengah jalan
    // Suara belum datang / tidak mau diputar (mis. autoplay diblokir) → ketik tanpa suara.
    // Langsung pindah mode di sini: lewat toTimed() akan memanggil progress() lagi tanpa henti.
    if (now - started > SPEECH_WAIT_MS) {
      mode = "timed";
      started = now;
    }
    return 0;
  }

  function render(text, waiting) {
    const key = waiting ? "\u0000" : text;
    if (key === rendered) return;
    rendered = key;
    lineEl.classList.toggle("thinking", waiting);
    lineEl.textContent = waiting ? "" : text;
  }

  return {
    el,
    say,
    note,
    hide,
    speechEnded,
    get visible() {
      return !el.hidden;
    },

    update(now) {
      if (!mode || el.hidden) return;
      const n = progress(now);
      if (n < 0) return hide();
      const { text } = subtitleAt(segs, n);
      render(text, mode === "speech" && n === 0);
      if (n >= total) {
        doneAt ||= now;
        if (now - doneAt > hold) el.classList.add("leaving");
        if (now - doneAt > hold + 400) hide();
      }
    },

    /** Letakkan di bawah badan Yuna. centerX = tengah Yuna, bottom = tepi bawah subtitle. */
    place(centerX, bottom, yunaWidth, yunaHeight) {
      const size = Math.round(Math.min(34, Math.max(22, yunaHeight * 0.045)));
      const width = Math.min(innerWidth - 24, Math.max(380, Math.min(680, yunaWidth * 1.5)));
      el.style.setProperty("--size", `${size}px`);
      el.style.width = `${Math.round(width)}px`;
      const left = Math.min(Math.max(centerX - width / 2, 12), innerWidth - width - 12);
      const top = Math.min(bottom, innerHeight - 8) - el.offsetHeight;
      el.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
    },
  };
}

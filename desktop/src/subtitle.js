/**
 * Subtitle jawaban Yuna di bawah badannya (seperti subtitle video): huruf besar putih dengan
 * garis tepi hitam, muncul sambil "diketik" seiring suara Yuna. Tanpa suara, diketik dengan
 * kecepatan baca biasa. Baris kecil di atasnya menampilkan status ("Aku dengerin…") atau
 * ucapanmu yang terdengar.
 */
import { plainText, subtitleAtTime, subtitleSegments, subtitleTimeline } from "./text.js";

const HOLD_MS = 2600; // tetap tampil sebentar setelah selesai
const SPEECH_WAIT_MS = 20000; // suara tak kunjung datang → ketik tanpa suara

export function createSubtitle({ voice }) {
  const el = document.getElementById("subtitle");
  el.innerHTML = '<p class="note"></p><p class="line"></p>';
  const noteEl = el.querySelector(".note");
  const lineEl = el.querySelector(".line");

  // Baris yang sedang tampil
  let segs = [];
  let timeline = null; // jadwal tiap baris (detik), lihat subtitleTimeline
  let timelineFor = 0; // perkiraan panjang suara (detik) yang dipakai jadwal sekarang
  let mode = ""; // "" | "timed" | "speech"
  let started = 0; // waktu mulai jadwal (mode timed)
  let audioTime = 0; // posisi suara terakhir (detik), untuk melanjutkan setelah suara selesai
  let doneAt = 0;
  let hold = HOLD_MS;
  let rendered = "";
  let cues = []; // [{ at: 0..1, run }] dipanggil saat subtitle sampai di bagian itu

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
  function say(text, { speech = false, hold: holdMs = HOLD_MS, cues: newCues = [] } = {}) {
    const clean = plainText(text);
    cues = [...newCues].sort((a, b) => a.at - b.at);
    if (!clean) {
      cues.forEach((c) => c.run());
      cues = [];
      return hide();
    }
    segs = subtitleSegments(clean);
    timeline = speech ? null : subtitleTimeline(segs); // dengan suara: dibuat saat panjang suaranya diketahui
    audioTime = 0;
    mode = speech ? "speech" : "timed";
    started = performance.now();
    doneAt = 0;
    hold = holdMs;
    rendered = null;
    noteEl.textContent = "";
    show();
  }

  /**
   * Suara selesai (ok) atau gagal/tidak ada (false). Sisa baris yang belum selesai dibaca
   * dilanjutkan dengan jam biasa.
   */
  function speechEnded() {
    if (mode === "speech") toTimed(audioTime);
  }

  /** Lanjut tanpa suara mulai detik ke-t jadwal. */
  function toTimed(t) {
    timeline ||= subtitleTimeline(segs);
    mode = "timed";
    started = performance.now() - t * 1000;
  }

  /** Detik ke berapa di jadwal subtitle; null = menunggu suara, -1 = suara dihentikan. */
  function clock(now) {
    if (mode === "timed") return (now - started) / 1000;
    const c = voice.clock;
    if (c?.duration) {
      // Suara per kalimat: perkiraan panjangnya makin tepat tiap kalimat berikutnya dimuat
      if (!timeline || Math.abs(c.duration - timelineFor) > timelineFor * 0.05) {
        timeline = subtitleTimeline(segs, c.duration);
        timelineFor = c.duration;
      }
      audioTime = c.time;
      return c.time;
    }
    if (c) return null; // suara sedang dimuat
    if (timeline) return -1; // suara sempat diputar lalu dihentikan di tengah jalan
    // Suara belum datang / tidak mau diputar (mis. autoplay diblokir) → ketik tanpa suara
    if (now - started > SPEECH_WAIT_MS) {
      timeline = subtitleTimeline(segs);
      mode = "timed";
      started = now;
      return 0;
    }
    return null;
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
      const t = clock(now);
      if (t === null) return render("", true);
      if (t < 0) return hide();
      const { index, text, done } = subtitleAtTime(segs, timeline, t);
      render(text, false);
      if (cues.length) {
        const total = segs.at(-1).start + segs.at(-1).text.length || 1;
        const progress = done ? 1 : (segs[index].start + text.length) / total;
        while (cues.length && cues[0].at <= progress) cues.shift().run();
      }
      if (done) {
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

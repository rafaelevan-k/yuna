/**
 * Ngobrol dengan Yuna. Gelembung di atas kepalanya hanya untuk mengetik (muncul saat Yuna
 * diklik); jawaban Yuna selalu tampil sebagai subtitle (subtitle.js) sambil dibacakan (TTS).
 * Bicara lewat shortcut tidak memunculkan gelembung sama sekali.
 */
import { newSession, setName, speech, streamChat, transcribe, userName } from "./api.js";
import { emotionCues } from "./text.js";

const ICON = {
  voiceOn:
    '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
  voiceOff:
    '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/></svg>',
  fresh: '<svg viewBox="0 0 24 24"><path d="M12 5v14"/><path d="M5 12h14"/></svg>',
  close: '<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>',
  send: '<svg viewBox="0 0 24 24"><path d="m5 12 7-7 7 7"/><path d="M12 19V5"/></svg>',
  stop: '<svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>',
  mic: '<svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></svg>',
  screen:
    '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8"/><path d="M12 16v4"/></svg>',
};

const SCREEN_ASK = "Yuna, lihat layarku.";

/**
 * recorder: perekam mikrofon (recorder.js). onSending(true/false): dipanggil selama menunggu
 * jawaban, dipakai untuk menyembunyikan Yuna dari screenshot "lihat layarku".
 */
export function createChat({ voice, avatar, subtitle, recorder, onOpenChange, onSending, onNamed, onCancelHandsFree }) {
  const el = document.getElementById("bubble");
  el.innerHTML = `
    <header>
      <span class="name">Yuna</span>
      <button type="button" data-act="voice" class="icon"></button>
      <button type="button" data-act="fresh" class="icon" title="Obrolan baru" aria-label="Obrolan baru">${ICON.fresh}</button>
      <button type="button" data-act="close" class="icon" title="Tutup (Esc)" aria-label="Tutup">${ICON.close}</button>
    </header>
    <p class="you" hidden></p>
    <form>
      <input name="q" autocomplete="off" placeholder="Ngobrol sama Yuna…" maxlength="8000" />
      <button type="button" data-act="screen" class="icon" title="Lihat layarku" aria-label="Lihat layarku">${ICON.screen}</button>
      <button type="button" data-act="mic" class="icon mic" title="Bicara (atau tahan Ctrl+Alt)" aria-label="Bicara">${ICON.mic}</button>
      <button type="submit" class="send" aria-label="Kirim">${ICON.send}</button>
    </form>`;
  const youEl = el.querySelector(".you");
  const form = el.querySelector("form");
  const input = form.elements.q;
  const sendBtn = form.querySelector(".send");
  const voiceBtn = el.querySelector('[data-act="voice"]');
  const micBtn = el.querySelector('[data-act="mic"]');

  let open = false;
  let controller = null;
  let naming = false; // perkenalan: pesan berikutnya adalah nama panggilan pengguna
  let voiceOn = localStorage.getItem("yuna_desktop_voice") !== "off";

  function renderVoice() {
    voiceBtn.innerHTML = voiceOn ? ICON.voiceOn : ICON.voiceOff;
    voiceBtn.title = voiceOn ? "Suara aktif" : "Suara mati";
    voiceBtn.setAttribute("aria-label", voiceBtn.title);
  }
  renderVoice();

  el.hidden = true;

  function show() {
    open = true;
    el.hidden = false;
    onOpenChange?.(true);
    requestAnimationFrame(() => input.focus());
  }

  function hide() {
    open = false;
    el.hidden = true;
    onOpenChange?.(false);
  }

  /** Yuna bilang sesuatu (tanpa suara) lewat subtitle, mis. sapaan. hold = lama tampil setelah selesai. */
  function peek(text, hold) {
    subtitle.say(text, hold ? { hold } : {});
  }

  /**
   * Yuna mengucapkan sesuatu atas inisiatifnya sendiri (mis. pengingat): subtitle + suara
   * kalau suara aktif. hold = lama subtitle tetap tampil setelah selesai (ms).
   */
  function announce(text, hold = 12000) {
    voice.stop();
    subtitle.say(text, { speech: voiceOn, hold });
    return speak(text).then((done) => (done === "stopped" ? subtitle.hide() : subtitle.speechEnded(done)));
  }

  function sayError(message) {
    subtitle.say(message);
    avatar.setExpression("sad", 4);
  }

  /** true = selesai dibacakan, false = tanpa suara / gagal, "stopped" = dihentikan. */
  async function speak(text) {
    if (!voiceOn || !text.trim()) return false;
    try {
      const { urls, weights } = await speech(text);
      await voice.play(urls, weights);
      return true;
    } catch (err) {
      if (err.name === "AbortError") return "stopped";
      console.warn("TTS:", err.message);
      return false;
    }
  }

  const idlePlaceholder = () => (naming ? "Nama panggilanmu…" : "Ngobrol sama Yuna…");

  /**
   * Perkenalan pertama: Yuna menanyakan nama panggilan, dan pesan berikutnya (diketik atau
   * diucapkan) disimpan sebagai nama itu. Setelah itu Yuna memanggilmu dengan nama tersebut.
   */
  function askName() {
    naming = true;
    input.placeholder = idlePlaceholder();
    input.maxLength = 30;
    avatar.wave(2.5);
    avatar.setExpression("happy", 4);
    const intro = "Halo! Aku Yuna, asisten pribadimu ✨ Kita kenalan dulu yuk. Kamu mau aku panggil siapa? Ketik namamu di sini ya.";
    subtitle.say(intro, { hold: 20000 });
    show();
  }

  async function submitName(text) {
    const typed = text.trim();
    controller = new AbortController(); // sibuk: jangan kirim dua kali
    try {
      const name = await setName(typed);
      naming = false;
      input.maxLength = 8000;
      input.placeholder = idlePlaceholder();
      youEl.hidden = true;
      avatar.setExpression("happy", 4);
      avatar.wave(1.5);
      const hello = `Salam kenal, ${name}! Mulai sekarang aku panggil kamu ${name}. Klik aku atau tekan Ctrl+Shift+Space kalau butuh sesuatu, tahan Ctrl+Alt buat ngomong ya 😊`;
      subtitle.say(hello, { speech: voiceOn, hold: 8000 });
      speak(hello).then((done) => (done === "stopped" ? subtitle.hide() : subtitle.speechEnded(done)));
      onNamed?.(name);
    } catch (err) {
      sayError(`${err.message} Coba ketik lagi ya.`);
    } finally {
      controller = null;
    }
  }

  /** heard = teks dari ucapanmu (bicara), ditampilkan kecil di atas subtitle selama Yuna berpikir. */
  async function send(text, { heard = false } = {}) {
    if (controller || !text.trim()) return;
    if (naming) return submitName(text);
    voice.stop();
    youEl.textContent = text;
    youEl.hidden = false;
    subtitle.note(heard ? `“${text.trim()}”` : "", { thinking: true });
    avatar.setExpression("relaxed", 30, 0.6);
    controller = new AbortController();
    sendBtn.innerHTML = ICON.stop;
    sendBtn.setAttribute("aria-label", "Hentikan");
    await onSending?.(true);

    let reply = "";
    let spoken = null;
    const tags = [];
    try {
      await streamChat(
        text,
        (chunk) => (reply += chunk),
        controller.signal,
        (tag) => tags.push(tag),
        (summary) => (spoken = summary),
      );
      controller = null;
      if (spoken) reply = spoken; // ucapkan ringkasannya saja, bukan seluruh teks
      // Ekspresi berganti tepat saat subtitle sampai di kalimat yang ditandai model
      const cues = emotionCues(reply, tags).map(({ emotion, at }) => ({
        at,
        run: () => avatar.setExpression(emotion, 6, emotion === "relaxed" ? 0.7 : 1),
      }));
      subtitle.say(reply, { speech: voiceOn, cues });
      speak(reply).then((done) => (done === "stopped" ? subtitle.hide() : subtitle.speechEnded(done)));
    } catch (err) {
      if (err.name === "AbortError") subtitle.hide();
      else sayError(err.message);
    } finally {
      onSending?.(false);
      controller = null;
      sendBtn.innerHTML = ICON.send;
      sendBtn.setAttribute("aria-label", "Kirim");
    }
  }

  // ------------------------------------------------------------------ bicara (speech-to-text)
  let listening = "";
  let handsFree = false; // mendengarkan karena dipanggil "Yuna" (bukan tombol / Ctrl+Alt)
  function setListening(state) {
    listening = state; // "" | "on" (merekam) | "busy" (mengenali suara)
    el.dataset.listening = state;
    micBtn.title = state === "on" ? "Selesai bicara" : "Bicara (atau tahan Ctrl+Alt)";
    micBtn.setAttribute("aria-label", state === "on" ? "Selesai bicara" : "Bicara");
    input.placeholder = state === "on" ? "Aku dengerin…" : state === "busy" ? "Bentar, aku cerna dulu…" : idlePlaceholder();
    input.disabled = Boolean(state);
  }

  /** Mulai mendengarkan (tombol mic atau tahan shortcut). false = sedang sibuk, tidak mendengarkan. */
  function listen() {
    if (!recorder || listening || controller) return false;
    voice.stop();
    setListening("on");
    subtitle.note("Aku dengerin…");
    avatar.setExpression("relaxed", 60, 0.6);
    recorder.start().catch((err) => {
      setListening("");
      sayError(err.message);
    });
    return true;
  }

  /**
   * Dipanggil dengan "Yuna" tanpa perintah: dengarkan ucapan berikutnya tanpa tombol.
   * capture = Promise<Blob | null> (null = diam saja).
   */
  async function listenHandsFree(capture) {
    if (listening || controller) return false;
    voice.stop();
    handsFree = true;
    setListening("on");
    subtitle.note("Ya? Aku dengerin…");
    avatar.setExpression("relaxed", 60, 0.6);
    const blob = await capture;
    if (!handsFree || listening !== "on") return true; // dibatalkan (Esc / tombol mic)
    if (!blob) {
      handsFree = false;
      setListening("");
      subtitle.hide();
      avatar.setExpression("neutral", 0.1);
      return true;
    }
    await finishListening(blob);
    return true;
  }

  /** Perintah yang sudah terdengar bersama "Yuna, ..." → langsung dikirim. */
  function sendHeard(text) {
    if (controller || listening) return false;
    send(text, { heard: true });
    return true;
  }

  /** Selesai bicara: rekaman → teks → dikirim seperti pesan biasa. */
  async function finishListening(recorded) {
    if (listening !== "on") return;
    const fromWake = handsFree;
    handsFree = false;
    setListening("busy");
    subtitle.note("", { thinking: true });
    try {
      const blob = fromWake ? recorded : await recorder.stop();
      const text = blob ? (await transcribe(blob)).trim() : "";
      setListening("");
      if (text) send(text, { heard: true });
      else {
        avatar.setExpression("relaxed", 2);
        subtitle.say(`Hmm? Aku nggak dengar apa-apa, ${userName()}. Coba lagi ya.`);
      }
    } catch (err) {
      setListening("");
      sayError(err.message);
    } finally {
      if (open) requestAnimationFrame(() => input.focus());
    }
  }

  function cancelListening() {
    if (listening !== "on") return false;
    if (handsFree) {
      handsFree = false;
      onCancelHandsFree?.();
    } else recorder.cancel();
    setListening("");
    subtitle.hide();
    avatar.setExpression("neutral", 0.1);
    return true;
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (controller) return controller.abort();
    const text = input.value;
    input.value = "";
    send(text);
  });

  el.addEventListener("click", (e) => {
    const act = e.target.closest("button")?.dataset.act;
    if (act === "close") hide();
    if (act === "mic") handsFree ? cancelListening() : listening === "on" ? finishListening() : listen();
    if (act === "screen" && !controller && !listening) {
      const extra = input.value.trim();
      input.value = "";
      send(extra ? `${SCREEN_ASK} ${extra}` : `${SCREEN_ASK} Ada apa di situ?`);
    }
    if (act === "voice") {
      voiceOn = !voiceOn;
      localStorage.setItem("yuna_desktop_voice", voiceOn ? "on" : "off");
      if (!voiceOn) voice.stop();
      renderVoice();
    }
    if (act === "fresh") {
      controller?.abort();
      voice.stop();
      newSession();
      youEl.hidden = true;
      subtitle.say(`Oke, kita mulai obrolan baru. Ada apa, ${userName()}?`);
      input.focus();
    }
  });

  addEventListener("keydown", (e) => {
    if (e.key === "Escape" && cancelListening()) return;
    if (e.key === "Escape" && open) hide();
  });

  return {
    el,
    get open() {
      return open;
    },
    get visible() {
      return !el.hidden;
    },
    show,
    hide,
    peek,
    announce,
    askName,
    get naming() {
      return naming;
    },
    /** Sedang menunggu jawaban atau mendengarkan: jangan disela pengingat. */
    get busy() {
      return Boolean(controller) || Boolean(listening);
    },
    listen,
    listenHandsFree,
    sendHeard,
    finishListening,
    cancelListening,
    get listening() {
      return listening;
    },
    toggle: () => (open ? hide() : show()),

    /** Letakkan gelembung di atas kepala Yuna (koordinat layar CSS), tetap di dalam layar. */
    /** halfWidth = setengah lebar Yuna; dipakai saat Yuna besar dan tidak ada ruang di atas kepala. */
    place(centerX, headTop, halfWidth = 0) {
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      let left = Math.min(Math.max(centerX - w / 2, 12), innerWidth - w - 12);
      let top = headTop - h - 14;
      const roomAbove = top >= 12;
      const beside = !roomAbove && halfWidth > 140; // Yuna besar → gelembung di samping kepala
      el.classList.toggle("below", !roomAbove && !beside);
      el.classList.toggle("side", beside);
      if (beside) {
        const gap = halfWidth * 0.45;
        left = centerX + gap + w <= innerWidth - 12 ? centerX + gap : centerX - gap - w;
        left = Math.min(Math.max(left, 12), innerWidth - w - 12);
        top = Math.min(Math.max(headTop + 30, 12), innerHeight - h - 12);
      } else if (!roomAbove) top = headTop + 80; // terlalu tinggi (Yuna sedang diangkat) → taruh di bawah kepala
      el.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
      el.style.setProperty("--tail", `${Math.round(Math.min(Math.max(centerX - left, 28), w - 28))}px`);
    },
  };
}

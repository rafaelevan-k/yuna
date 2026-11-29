/**
 * Gelembung chat di atas kepala Yuna. Memakai backend yang sama dengan web app,
 * lalu jawaban dibacakan (TTS) sambil mulut Yuna bergerak.
 */
import { newSession, speechUrl, streamChat } from "./api.js";
import { formatReply, moodOf } from "./text.js";

const ICON = {
  voiceOn:
    '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
  voiceOff:
    '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/></svg>',
  fresh: '<svg viewBox="0 0 24 24"><path d="M12 5v14"/><path d="M5 12h14"/></svg>',
  close: '<svg viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>',
  send: '<svg viewBox="0 0 24 24"><path d="m5 12 7-7 7 7"/><path d="M12 19V5"/></svg>',
  stop: '<svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>',
};

export function createChat({ voice, avatar, onOpenChange }) {
  const el = document.getElementById("bubble");
  el.innerHTML = `
    <header>
      <span class="name">Yuna</span>
      <button type="button" data-act="voice" class="icon"></button>
      <button type="button" data-act="fresh" class="icon" title="Obrolan baru" aria-label="Obrolan baru">${ICON.fresh}</button>
      <button type="button" data-act="close" class="icon" title="Tutup (Esc)" aria-label="Tutup">${ICON.close}</button>
    </header>
    <div class="log" aria-live="polite">
      <p class="you" hidden></p>
      <div class="reply"></div>
    </div>
    <form>
      <input name="q" autocomplete="off" placeholder="Ngobrol sama Yuna…" maxlength="8000" />
      <button type="submit" class="send" aria-label="Kirim">${ICON.send}</button>
    </form>`;
  const youEl = el.querySelector(".you");
  const replyEl = el.querySelector(".reply");
  const logEl = el.querySelector(".log");
  const form = el.querySelector("form");
  const input = form.elements.q;
  const sendBtn = form.querySelector(".send");
  const voiceBtn = el.querySelector('[data-act="voice"]');

  let open = false;
  let peekTimer = null;
  let controller = null;
  let voiceOn = localStorage.getItem("yuna_desktop_voice") !== "off";

  function renderVoice() {
    voiceBtn.innerHTML = voiceOn ? ICON.voiceOn : ICON.voiceOff;
    voiceBtn.title = voiceOn ? "Suara aktif" : "Suara mati";
    voiceBtn.setAttribute("aria-label", voiceBtn.title);
  }
  renderVoice();

  function setMode(mode) {
    el.dataset.mode = mode; // "chat" | "peek" | ""
    el.hidden = !mode;
  }
  setMode("");

  function setReply(html, { error = false } = {}) {
    replyEl.innerHTML = html;
    replyEl.classList.toggle("error", error);
    logEl.scrollTop = logEl.scrollHeight;
  }

  function show() {
    clearTimeout(peekTimer);
    open = true;
    setMode("chat");
    onOpenChange?.(true);
    requestAnimationFrame(() => input.focus());
  }

  function hide() {
    open = false;
    setMode("");
    onOpenChange?.(false);
  }

  /** Pesan singkat tanpa kolom input, hilang sendiri. */
  function peek(text, ms = 4500) {
    if (open) return setReply(formatReply(text));
    youEl.hidden = true;
    setReply(formatReply(text));
    setMode("peek");
    clearTimeout(peekTimer);
    peekTimer = setTimeout(() => !open && setMode(""), ms);
  }

  async function speak(text) {
    if (!voiceOn || !text.trim()) return;
    try {
      await voice.play(await speechUrl(text));
    } catch (err) {
      if (err.name !== "AbortError") console.warn("TTS:", err.message);
    }
  }

  async function send(text) {
    if (controller || !text.trim()) return;
    voice.stop();
    youEl.textContent = text;
    youEl.hidden = false;
    setReply('<span class="thinking">Sebentar</span>');
    avatar.setExpression("relaxed", 30, 0.6);
    controller = new AbortController();
    sendBtn.innerHTML = ICON.stop;
    sendBtn.setAttribute("aria-label", "Hentikan");

    let reply = "";
    try {
      await streamChat(
        text,
        (chunk) => {
          reply += chunk;
          setReply(formatReply(reply));
        },
        controller.signal,
      );
      avatar.setExpression(moodOf(reply), 5);
      controller = null;
      speak(reply);
    } catch (err) {
      if (err.name === "AbortError") setReply(formatReply(reply ? `${reply}\n\n_(dihentikan)_` : "_(dihentikan)_"));
      else {
        setReply(formatReply(err.message), { error: true });
        avatar.setExpression("sad", 4);
      }
    } finally {
      controller = null;
      sendBtn.innerHTML = ICON.send;
      sendBtn.setAttribute("aria-label", "Kirim");
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (controller) return controller.abort();
    const text = input.value;
    input.value = "";
    send(text);
  });

  el.addEventListener("click", (e) => {
    if (el.dataset.mode === "peek") return show();
    const act = e.target.closest("button")?.dataset.act;
    if (act === "close") hide();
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
      setReply(formatReply("Oke, kita mulai obrolan baru. Ada apa, Revs?"));
      input.focus();
    }
  });

  addEventListener("keydown", (e) => {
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
    toggle: () => (open ? hide() : show()),

    /** Letakkan gelembung di atas kepala Yuna (koordinat layar CSS), tetap di dalam layar. */
    place(centerX, headTop) {
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      const left = Math.min(Math.max(centerX - w / 2, 12), innerWidth - w - 12);
      let top = headTop - h - 14;
      el.classList.toggle("below", top < 12);
      if (top < 12) top = headTop + 80; // terlalu tinggi (Yuna sedang diangkat) → taruh di bawah kepala
      el.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
      el.style.setProperty("--tail", `${Math.round(Math.min(Math.max(centerX - left, 28), w - 28))}px`);
    },
  };
}

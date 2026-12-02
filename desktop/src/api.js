/**
 * Komunikasi dengan backend Yuna (sama dengan web app: sesi, model, persona, TTS).
 * Alamat backend bisa diganti lewat localStorage "yuna_api_base".
 */
export const API_BASE = (localStorage.getItem("yuna_api_base") || "http://127.0.0.1:8000").replace(/\/$/, "");

const OFFLINE = "Aku nggak bisa terhubung ke backend Yuna. Nyalakan servernya dulu ya, Revs.";

async function errorFrom(res) {
  const data = await res.json().catch(() => ({}));
  const detail = Array.isArray(data?.detail) ? data.detail.map((d) => d.msg).join(", ") : data?.detail;
  return new Error(detail || `Server error (${res.status})`);
}

/** Sesi khusus desktop, tetap muncul di riwayat web app (mode chat). */
export function sessionId() {
  let id = localStorage.getItem("yuna_desktop_session");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("yuna_desktop_session", id);
  }
  return id;
}

export function newSession() {
  localStorage.removeItem("yuna_desktop_session");
  return sessionId();
}

/** Parser Server-Sent Events yang tahan event terpotong di tengah. */
export function createSSEParser() {
  let buffer = "";
  return {
    push(text) {
      buffer += text.replace(/\r\n/g, "\n");
      const events = [];
      let sep;
      while ((sep = buffer.indexOf("\n\n")) !== -1) {
        const raw = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        let event = "message";
        const data = [];
        for (const line of raw.split("\n")) {
          if (line.startsWith(":")) continue;
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
        }
        if (event !== "message" || data.length) events.push({ event, data: data.join("\n") });
      }
      return events;
    },
  };
}

/** Kirim pesan; onChunk dipanggil untuk setiap potongan jawaban. */
export async function streamChat(message, onChunk, signal) {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, mode: "chat", session_id: sessionId() }),
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new Error(OFFLINE);
  }
  if (!res.ok || !res.body) throw await errorFrom(res);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = createSSEParser();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    for (const { event, data } of parser.push(decoder.decode(value, { stream: true }))) {
      if (event === "end") return;
      if (event === "error") throw new Error(data);
      if (event === "message") onChunk(data);
    }
  }
}

/**
 * Suara Yuna untuk teks ini: { urls, weights }. Dengan AivisSpeech jawaban dipecah per kalimat
 * (urls berurutan, weights = panjang teks tiap kalimat) supaya kalimat pertama bisa langsung
 * diputar sementara sisanya masih dibuat backend.
 */
export async function speech(text) {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, parts: true }),
    });
  } catch {
    throw new Error(OFFLINE);
  }
  if (!res.ok) throw await errorFrom(res);
  const data = await res.json();
  const paths = data.audio_urls ?? [data.audio_url];
  return { urls: paths.map((p) => `${API_BASE}${p}`), weights: data.weights ?? paths.map(() => 1) };
}

/** Rekaman suara → teks (Whisper lokal di backend). */
export async function transcribe(blob) {
  const form = new FormData();
  form.append("audio", blob, blob.type.includes("ogg") ? "rekaman.ogg" : "rekaman.webm");
  let res;
  try {
    res = await fetch(`${API_BASE}/api/stt`, { method: "POST", body: form });
  } catch {
    throw new Error(OFFLINE);
  }
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()).text;
}

/** Siapkan model speech-to-text di latar belakang (rekaman pertama jadi cepat). */
export function warmUpSpeech() {
  return fetch(`${API_BASE}/api/stt/warmup`, { method: "POST" }).catch(() => {});
}

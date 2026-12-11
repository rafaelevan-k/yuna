/**
 * Komunikasi dengan backend Yuna (sama dengan web app: sesi, model, persona, TTS).
 * Alamat backend bisa diganti lewat localStorage "yuna_api_base".
 */
export const API_BASE = (localStorage.getItem("yuna_api_base") || "http://127.0.0.1:8000").replace(/\/$/, "");

const NAME_KEY = "yuna_user_name";
/**
 * Nama panggilan pengguna. Sumbernya backend (GET /api/profile); salinannya disimpan di sini
 * supaya teks Yuna tetap memakai nama itu saat backend belum menyala. "Kak" = belum kenalan.
 */
export const userName = () => localStorage.getItem(NAME_KEY) || "Kak";

const offline = () => `Aku nggak bisa terhubung ke backend Yuna. Nyalakan servernya dulu ya, ${userName()}.`;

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

/**
 * Kirim pesan; onChunk dipanggil untuk setiap potongan jawaban. onEmotion({ emotion, at }):
 * ekspresi yang dipilih model, at = posisi huruf di jawaban tempat ekspresi itu mulai.
 */
export async function streamChat(message, onChunk, signal, onEmotion, onSpoken) {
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
    throw new Error(offline());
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
      else if (event === "emotion") {
        try {
          onEmotion?.(JSON.parse(data));
        } catch {
          // event rusak: abaikan, ekspresi jatuh ke tebakan dari isi jawaban
        }
      } else if (event === "spoken") {
        // Versi singkat untuk diucapkan (mis. ringkasan draf email; teks lengkapnya di Pengaturan)
        try {
          const spoken = JSON.parse(data);
          if (typeof spoken === "string" && spoken.trim()) onSpoken?.(spoken);
        } catch {
          // event rusak: abaikan, yang diucapkan teks lengkapnya
        }
      }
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
    throw new Error(offline());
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
    throw new Error(offline());
  }
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()).text;
}

/** Siapkan model speech-to-text di latar belakang (rekaman pertama jadi cepat). wake = juga model wake word. */
export function warmUpSpeech(wake = false) {
  return fetch(`${API_BASE}/api/stt/warmup${wake ? "?wake=true" : ""}`, { method: "POST" }).catch(() => {});
}

/** Potongan ucapan (WAV) → { wake, command }: apakah Yuna dipanggil, dan perintah setelahnya. */
export async function detectWake(wav) {
  const form = new FormData();
  form.append("audio", wav, "ucapan.wav");
  let res;
  try {
    res = await fetch(`${API_BASE}/api/stt/wake`, { method: "POST", body: form });
  } catch {
    throw new Error(offline());
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

// ------------------------------------------------------------------ model kustom (VRM)
/** Daftar model yang pernah diupload: [{ id, name, kind, size, created_at }]. */
export async function listAvatars() {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/avatars`);
  } catch {
    throw new Error(offline());
  }
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()).avatars;
}

/**
 * Upload satu model VRM. onProgress(0..1) dipanggil selama file terkirim (pakai XHR karena
 * fetch belum bisa melaporkan progres upload). Return entri model yang tersimpan.
 */
export function uploadAvatar({ name, kind, file }, onProgress = () => {}) {
  const form = new FormData();
  form.append("name", name);
  form.append("kind", kind);
  form.append("file", file, file.name);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/api/avatars`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new Error(offline()));
    xhr.onload = () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        // respons bukan JSON
      }
      if (xhr.status >= 200 && xhr.status < 300) return resolve(data);
      const detail = Array.isArray(data?.detail) ? data.detail.map((d) => d.msg).join(", ") : data?.detail;
      reject(new Error(detail || `Server error (${xhr.status})`));
    };
    xhr.send(form);
  });
}

export async function deleteAvatar(id) {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/avatars/${encodeURIComponent(id)}`, { method: "DELETE" });
  } catch {
    throw new Error(offline());
  }
  if (!res.ok && res.status !== 404) throw await errorFrom(res);
}

// ------------------------------------------------------------------ profil (nama panggilan & memori)
/** { name, facts, auto_learn }. name "" = pengguna baru, belum kenalan. */
export async function getProfile() {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/profile`);
  } catch {
    throw new Error(offline());
  }
  if (!res.ok) throw await errorFrom(res);
  const profile = await res.json();
  if (profile.name) localStorage.setItem(NAME_KEY, profile.name);
  else localStorage.removeItem(NAME_KEY);
  return profile;
}

/** Briefing pagi { text, weather, schedule, news } (cuaca & berita butuh internet). */
export async function getBriefing() {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/briefing`);
  } catch {
    throw new Error(offline());
  }
  if (!res.ok) throw await errorFrom(res);
  return res.json();
}

/** Simpan nama panggilan. Return nama yang tersimpan (sudah dirapikan backend). */
export async function setName(name) {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/profile`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
  } catch {
    throw new Error(offline());
  }
  if (!res.ok) throw await errorFrom(res);
  const profile = await res.json();
  localStorage.setItem(NAME_KEY, profile.name);
  return profile.name;
}

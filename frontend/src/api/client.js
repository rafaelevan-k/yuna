/**
 * Semua komunikasi dengan backend Yuna ada di sini.
 * Alamat backend bisa di-override lewat .env: VITE_API_BASE=http://127.0.0.1:8000
 */
export const API_BASE = (import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function errorMessage(data, status) {
  const detail = Array.isArray(data?.detail) ? data.detail.map((d) => d.msg).join(", ") : data?.detail;
  return detail || `Server error (${status})`;
}

async function request(path, { method = "GET", json, body, signal } = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      signal,
      headers: json !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: json !== undefined ? JSON.stringify(json) : body,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError("Tidak bisa terhubung ke backend Yuna. Pastikan server sedang berjalan.", 0);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status);
  return data;
}

/** URL absolut untuk path media dari backend (mis. audio TTS). */
export const mediaUrl = (path) => `${API_BASE}${path}`;

// ------------------------------------------------------------------ chat
/**
 * Kirim pesan dan baca jawaban sebagai Server-Sent Events.
 * (EventSource hanya bisa GET, jadi parsing dilakukan manual dari fetch POST.)
 */
/** onAttachment: dipanggil kalau backend melampirkan file sendiri (mis. screenshot "lihat layarku"). */
export async function streamChat({ message, mode, sessionId, attachment = null }, onChunk, signal, onUsage, onAttachment) {
  let res;
  try {
    res = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, mode, session_id: sessionId, attachment }),
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError("Tidak bisa terhubung ke backend Yuna. Pastikan server sedang berjalan.", 0);
  }
  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(errorMessage(data, res.status), res.status);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = createSSEParser();

  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    for (const { event, data } of parser.push(decoder.decode(value, { stream: true }))) {
      if (event === "end") return;
      if (event === "error") throw new ApiError(data, res.status);
      if (event === "usage") {
        onUsage?.(JSON.parse(data));
        continue;
      }
      if (event === "attachment") {
        onAttachment?.(JSON.parse(data).attachment);
        continue;
      }
      if (event !== "message") continue; // event baru yang belum dikenal: jangan jadi teks jawaban
      onChunk(data);
    }
  }
}

/**
 * Parser Server-Sent Events yang menerima teks per potongan (bisa terpotong
 * di tengah event). push() mengembalikan event yang sudah lengkap.
 */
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
        const dataLines = [];
        for (const line of raw.split("\n")) {
          if (line.startsWith(":")) continue; // komentar / handshake
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) {
            const v = line.slice(5);
            dataLines.push(v.startsWith(" ") ? v.slice(1) : v);
          }
        }
        if (event !== "message" || dataLines.length) events.push({ event, data: dataLines.join("\n") });
      }
      return events;
    },
  };
}

/** { used, limit, estimated }: token konteks sesi dibanding batas konteks model. */
export const getContextUsage = (sessionId, mode) =>
  request(`/api/chat/context?session_id=${encodeURIComponent(sessionId)}&mode=${encodeURIComponent(mode)}`);

export const getHistory = (sessionId) => request(`/api/chat/history?session_id=${encodeURIComponent(sessionId)}`);

// ------------------------------------------------------------------ sessions
export const listSessions = (mode) => request(`/api/sessions?mode=${encodeURIComponent(mode)}`);
export const renameSession = (id, title) =>
  request(`/api/sessions/${encodeURIComponent(id)}`, { method: "PATCH", json: { title } });
export const deleteSession = (id) => request(`/api/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });

// ------------------------------------------------------------------ files
export function uploadFile(file) {
  const form = new FormData();
  form.append("file", file);
  return request("/api/files", { method: "POST", body: form });
}

/** URL thumbnail untuk gambar yang sudah diupload. */
export const filePreviewUrl = (filename) => mediaUrl(`/api/files/${encodeURIComponent(filename)}/preview`);

// ------------------------------------------------------------------ settings
export const getSettings = () => request("/api/settings");

// ------------------------------------------------------------------ profil (nama panggilan & memori)
/** { name, facts, auto_learn }. name "" = pengguna baru, belum kenalan. */
export const getProfile = () => request("/api/profile");
export const saveProfile = (patch) => request("/api/profile", { method: "PATCH", json: patch });
export const saveSettings = (patch) => request("/api/settings", { method: "POST", json: patch });

// ------------------------------------------------------------------ tts
export const synthesizeSpeech = (text) => request("/api/tts", { method: "POST", json: { text } });

// ------------------------------------------------------------------ project (mode coding)
/** Project terakhir dipakai: [{ root, name, state, files, chunks, error }] */
export const listProjects = () => request("/api/projects").then((d) => d.projects);
/** Buka dialog pilih folder Windows di PC; { path } atau { path: null } kalau dibatalkan. */
export const pickFolder = (initial = "") =>
  request("/api/projects/pick", { method: "POST", json: initial ? { path: initial } : undefined });
export const reindexProject = (path) => request("/api/projects/reindex", { method: "POST", json: { path } });
export const getSessionProject = (sessionId) =>
  request(`/api/sessions/${encodeURIComponent(sessionId)}/project`).then((d) => d.project);
export const setSessionProject = (sessionId, path) =>
  request(`/api/sessions/${encodeURIComponent(sessionId)}/project`, { method: "PUT", json: { path } }).then(
    (d) => d.project,
  );

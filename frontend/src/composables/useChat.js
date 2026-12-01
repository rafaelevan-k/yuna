import { computed, ref, watch } from "vue";
import { getContextUsage, getHistory, streamChat, uploadFile } from "@/api/client";
import { nowTime } from "@/utils/time";

const LEGACY_KEY = "yuna_session_id";
const keyFor = (mode) => `yuna_session_${mode}`;

/** Sesi aktif disimpan per mode, jadi Chat dan Coding punya percakapan masing-masing. */
function storedSessionId(mode) {
  let id = localStorage.getItem(keyFor(mode));
  // Versi lama memakai satu sesi untuk semua mode → jadikan milik mode chat
  if (!id && mode === "chat") id = localStorage.getItem(LEGACY_KEY);
  if (!id) id = crypto.randomUUID();
  localStorage.setItem(keyFor(mode), id);
  return id;
}

const formatTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function useChat(mode, { onReplyDone } = {}) {
  const sessionId = ref(storedSessionId(mode.value));
  const messages = ref([]);
  const controller = ref(null);
  const isStreaming = computed(() => controller.value !== null);
  const contextUsage = ref(null); // { used, limit, estimated }

  async function refreshContext() {
    const requested = sessionId.value;
    try {
      const usage = await getContextUsage(requested, mode.value);
      if (sessionId.value === requested) contextUsage.value = usage;
    } catch {
      // backend belum jalan
    }
  }

  const push = (role, text, extra = {}) => {
    messages.value.push({ id: crypto.randomUUID(), role, text, time: nowTime(), ...extra });
    return messages.value[messages.value.length - 1];
  };

  /** Tampilkan percakapan sesi aktif (riwayatnya tersimpan di backend). */
  async function loadHistory() {
    const requested = sessionId.value;
    try {
      const { messages: saved } = await getHistory(requested);
      if (sessionId.value !== requested) return; // user sudah pindah sesi
      messages.value = saved.map((m) => ({
        id: crypto.randomUUID(),
        role: m.role === "assistant" ? "yuna" : "user",
        text: m.content,
        time: formatTime(m.timestamp),
        ...(m.attachment && { attachment: m.attachment }),
        restored: true, // tidak perlu animasi masuk
      }));
      refreshContext();
    } catch {
      // backend belum jalan: biarkan kosong, error akan terlihat saat mengirim pesan
    }
  }

  /** attachment: nama file hasil upload yang dibahas di pesan ini (tampil di gelembung pesan). */
  async function ask(text, attachment = null) {
    const asked = push("user", text, attachment ? { attachment } : {});
    const reply = push("yuna", "", { streaming: true, prompt: text, attachment });
    controller.value = new AbortController();

    try {
      await streamChat(
        { message: text, mode: mode.value, sessionId: sessionId.value, attachment },
        (chunk) => (reply.text += chunk),
        controller.value.signal,
        (usage) => (contextUsage.value = usage),
        (name) => (asked.attachment = name), // screenshot "lihat layarku" tampil di pesan user
      );
      onReplyDone?.(sessionId.value);
    } catch (err) {
      reply.failed = true;
      const note = err.name === "AbortError" ? "_(dihentikan)_" : `⚠️ ${err.message}`;
      reply.text += reply.text ? `\n\n${note}` : note;
    } finally {
      reply.streaming = false;
      controller.value = null;
    }
  }

  async function send(text, file = null) {
    if (isStreaming.value || (!text.trim() && !file)) return;

    let attachment = null;
    if (file) {
      try {
        ({ filename: attachment } = await uploadFile(file));
      } catch (err) {
        push("yuna", `⚠️ Upload gagal: ${err.message}`);
        return;
      }
      if (!text.trim()) text = "Jelaskan isi file ini";
    }
    await ask(text, attachment);
  }

  /** Kirim ulang pertanyaan dari jawaban yang gagal / dihentikan. */
  async function retry(messageId) {
    const idx = messages.value.findIndex((m) => m.id === messageId);
    const failed = messages.value[idx];
    if (isStreaming.value || !failed?.prompt) return;
    // Hapus pasangan pertanyaan + jawaban gagal (backend tidak menyimpannya)
    messages.value.splice(idx - 1, 2);
    await ask(failed.prompt, failed.attachment);
  }

  const stop = () => controller.value?.abort();

  function activate(id) {
    stop();
    sessionId.value = id;
    localStorage.setItem(keyFor(mode.value), id);
    messages.value = [];
    contextUsage.value = null;
    refreshContext();
  }

  /** Buka sesi dari riwayat. */
  async function openSession(id) {
    if (id === sessionId.value) return;
    activate(id);
    await loadHistory();
  }

  /** Mulai percakapan baru. Riwayat lama tetap tersimpan di backend. */
  function newChat() {
    activate(crypto.randomUUID());
  }

  // Pindah mode → buka sesi terakhir di mode itu
  watch(mode, (m) => {
    stop();
    sessionId.value = storedSessionId(m);
    messages.value = [];
    contextUsage.value = null;
    loadHistory();
  });

  return {
    sessionId,
    messages,
    isStreaming,
    contextUsage,
    refreshContext,
    send,
    retry,
    stop,
    newChat,
    openSession,
    loadHistory,
  };
}

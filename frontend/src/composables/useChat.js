import { computed, ref } from "vue";
import { getHistory, streamChat, uploadFile } from "@/api/client";
import { nowTime } from "@/utils/time";

const SESSION_KEY = "yuna_session_id";

function storedSessionId() {
  let id = localStorage.getItem(SESSION_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(SESSION_KEY, id);
  }
  return id;
}

const formatTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function useChat(mode) {
  const sessionId = ref(storedSessionId());
  const messages = ref([]);
  const controller = ref(null);
  const isStreaming = computed(() => controller.value !== null);

  const push = (role, text, extra = {}) => {
    messages.value.push({ id: crypto.randomUUID(), role, text, time: nowTime(), ...extra });
    return messages.value[messages.value.length - 1];
  };

  /** Tampilkan lagi percakapan sesi ini (riwayatnya tersimpan di backend). */
  async function loadHistory() {
    try {
      const { messages: saved } = await getHistory(sessionId.value);
      messages.value = saved.map((m) => ({
        id: crypto.randomUUID(),
        role: m.role === "assistant" ? "yuna" : "user",
        text: m.content,
        time: formatTime(m.timestamp),
        restored: true, // tidak perlu animasi masuk
      }));
    } catch {
      // backend belum jalan: biarkan kosong, error akan terlihat saat mengirim pesan
    }
  }

  async function ask(text) {
    push("user", text);
    const reply = push("yuna", "", { streaming: true, prompt: text });
    controller.value = new AbortController();

    try {
      await streamChat(
        { message: text, mode: mode.value, sessionId: sessionId.value },
        (chunk) => (reply.text += chunk),
        controller.value.signal,
      );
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

    if (file) {
      try {
        const { filename } = await uploadFile(file);
        push("user", `📎 Uploaded: ${filename}`);
        if (!text.trim()) text = `Jelaskan isi file ${filename}`;
      } catch (err) {
        push("yuna", `⚠️ Upload gagal: ${err.message}`);
        return;
      }
    }
    await ask(text);
  }

  /** Kirim ulang pertanyaan dari jawaban yang gagal / dihentikan. */
  async function retry(messageId) {
    const idx = messages.value.findIndex((m) => m.id === messageId);
    const failed = messages.value[idx];
    if (isStreaming.value || !failed?.prompt) return;
    // Hapus pasangan pertanyaan + jawaban gagal (backend tidak menyimpannya)
    messages.value.splice(idx - 1, 2);
    await ask(failed.prompt);
  }

  const stop = () => controller.value?.abort();

  /** Mulai percakapan baru. Riwayat lama tetap tersimpan di backend. */
  function newChat() {
    stop();
    sessionId.value = crypto.randomUUID();
    localStorage.setItem(SESSION_KEY, sessionId.value);
    messages.value = [];
  }

  return { messages, isStreaming, send, retry, stop, newChat, loadHistory };
}

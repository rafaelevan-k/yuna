import { computed, ref } from "vue";
import { streamChat, uploadFile } from "@/api/client";
import { nowTime } from "@/utils/time";

function getSessionId() {
  let id = localStorage.getItem("yuna_session_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("yuna_session_id", id);
  }
  return id;
}

export function useChat(mode) {
  const sessionId = getSessionId();
  const messages = ref([]);
  const controller = ref(null);
  const isStreaming = computed(() => controller.value !== null);

  const push = (role, text, extra = {}) => {
    messages.value.push({ id: crypto.randomUUID(), role, text, time: nowTime(), ...extra });
    return messages.value[messages.value.length - 1];
  };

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

    push("user", text);
    const reply = push("yuna", "", { streaming: true });
    controller.value = new AbortController();

    try {
      await streamChat(
        { message: text, mode: mode.value, sessionId },
        (chunk) => (reply.text += chunk),
        controller.value.signal,
      );
    } catch (err) {
      if (err.name === "AbortError") reply.text += reply.text ? "\n\n_(dihentikan)_" : "_(dihentikan)_";
      else reply.text += `${reply.text ? "\n\n" : ""}⚠️ ${err.message}`;
    } finally {
      reply.streaming = false;
      controller.value = null;
    }
  }

  const stop = () => controller.value?.abort();

  return { messages, isStreaming, send, stop };
}

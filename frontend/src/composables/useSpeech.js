import { ref } from "vue";
import { mediaUrl, synthesizeSpeech } from "@/api/client";

export function useSpeech() {
  const speakingId = ref(null);
  const error = ref("");
  let audio = null;

  function stop() {
    audio?.pause();
    audio = null;
    speakingId.value = null;
  }

  async function speak(id, text) {
    if (speakingId.value === id) return stop(); // klik lagi = berhenti
    stop();
    speakingId.value = id;
    error.value = "";
    try {
      const { audio_url } = await synthesizeSpeech(text);
      if (speakingId.value !== id) return; // dibatalkan saat menunggu
      audio = new Audio(mediaUrl(audio_url));
      audio.onended = stop;
      await audio.play();
    } catch (err) {
      error.value = err.message;
      stop();
    }
  }

  return { speakingId, error, speak, stop };
}

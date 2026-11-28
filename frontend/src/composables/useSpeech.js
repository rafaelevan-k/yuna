import { ref } from "vue";
import { mediaUrl, synthesizeSpeech } from "@/api/client";

/**
 * Memutar suara jawaban Yuna.
 * preparingId: sudah diklik, audio belum mulai terdengar (tombol menampilkan "Menyiapkan…").
 * speakingId:  audio sedang diputar.
 * Klik lagi di pesan yang sama saat menyiapkan / memutar = batal / berhenti.
 */
export function useSpeech() {
  const preparingId = ref(null);
  const speakingId = ref(null);
  const error = ref("");
  let audio = null;
  let request = 0; // menandai klik terakhir, supaya respons lama diabaikan

  function stop() {
    request++;
    if (audio) {
      audio.pause();
      audio.removeAttribute("src");
      audio.load(); // putuskan streaming yang masih berjalan
    }
    audio = null;
    preparingId.value = null;
    speakingId.value = null;
  }

  async function speak(id, text) {
    if (preparingId.value === id || speakingId.value === id) return stop();
    stop();
    const current = ++request;
    preparingId.value = id;
    error.value = "";

    try {
      const { audio_url } = await synthesizeSpeech(text);
      if (current !== request) return;

      const player = new Audio(mediaUrl(audio_url));
      audio = player;
      player.addEventListener("playing", () => {
        if (current !== request) return;
        preparingId.value = null;
        speakingId.value = id;
      });
      player.addEventListener("ended", () => current === request && stop());
      player.addEventListener("error", () => {
        if (current !== request) return;
        error.value = "Audio gagal dimuat. Cek koneksi internet (Edge TTS butuh internet) lalu coba lagi.";
        stop();
      });
      await player.play();
    } catch (err) {
      if (current !== request || err.name === "AbortError") return;
      error.value =
        err.name === "NotAllowedError"
          ? "Browser memblokir pemutaran otomatis. Klik Dengarkan sekali lagi."
          : err.message;
      stop();
    }
  }

  return { preparingId, speakingId, error, speak, stop };
}

/**
 * Rekam suara dari mikrofon untuk dikirim ke speech-to-text backend.
 * Mikrofon hanya dibuka selama merekam, jadi indikator mic Windows tidak menyala terus.
 */
const MIME = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/webm"].find(
  (t) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(t),
);

export const MIN_RECORDING_MS = 400; // lebih pendek dari ini = tidak sengaja / tidak ada kata

export function createRecorder() {
  let stream = null;
  let recorder = null;
  let chunks = [];
  let startedAt = 0;
  let opening = null;

  function release() {
    stream?.getTracks().forEach((t) => t.stop());
    stream = null;
    recorder = null;
    opening = null;
  }

  return {
    get recording() {
      return Boolean(opening || recorder);
    },

    /** Mulai merekam (mikrofon dibuka sekarang). */
    start() {
      if (opening || recorder) return opening;
      chunks = [];
      opening = navigator.mediaDevices
        .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
        .then((s) => {
          if (!opening) {
            s.getTracks().forEach((t) => t.stop()); // dibatalkan sebelum mic sempat terbuka
            return;
          }
          stream = s;
          recorder = new MediaRecorder(s, MIME ? { mimeType: MIME } : undefined);
          recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
          recorder.start();
          startedAt = performance.now();
        })
        .catch((err) => {
          release();
          throw new Error(
            err.name === "NotAllowedError" || err.name === "NotFoundError"
              ? "Mikrofonnya nggak bisa aku pakai. Cek izin mikrofon di Windows ya, Revs."
              : `Mikrofon error: ${err.message}`,
          );
        });
      return opening;
    },

    /** Berhenti merekam → Blob audio, atau null kalau terlalu pendek / batal. */
    async stop() {
      if (opening) await opening.catch(() => {});
      if (!recorder) return release(), null;
      const rec = recorder;
      const done = new Promise((resolve) => (rec.onstop = resolve));
      rec.stop();
      await done;
      const long = performance.now() - startedAt >= MIN_RECORDING_MS;
      const type = rec.mimeType || "audio/webm";
      release();
      return long && chunks.length ? new Blob(chunks, { type }) : null;
    },

    cancel() {
      if (recorder?.state === "recording") recorder.stop();
      release();
    },
  };
}

/**
 * Rekam suara dari mikrofon untuk dikirim ke speech-to-text backend.
 *
 * Membuka mikrofon butuh beberapa ratus milidetik. Kalau mikrofon baru dibuka saat Revs mulai
 * bicara, suku kata pertama hilang ("putar lagu" terbaca "tar lagu"). Jadi setelah dipakai,
 * mikrofon dibiarkan terbuka sebentar (WARM_MS) supaya perintah suara berikutnya langsung
 * terekam; setelah itu ditutup lagi supaya indikator mic Windows tidak menyala terus.
 */
const MIME = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/webm"].find(
  (t) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(t),
);

export const MIN_RECORDING_MS = 400; // lebih pendek dari ini = tidak sengaja / tidak ada kata
export const WARM_MS = 2 * 60_000; // mikrofon tetap siap selama ini setelah terakhir dipakai

const CONSTRAINTS = { audio: { echoCancellation: true, noiseSuppression: true } };

function micError(err) {
  return new Error(
    err.name === "NotAllowedError" || err.name === "NotFoundError"
      ? "Mikrofonnya nggak bisa aku pakai. Cek izin mikrofon di Windows ya, Revs."
      : `Mikrofon error: ${err.message}`,
  );
}

/**
 * getMedia / Recorder / now bisa diganti untuk test.
 */
export function createRecorder({
  getMedia = (c) => navigator.mediaDevices.getUserMedia(c),
  Recorder = globalThis.MediaRecorder,
  now = () => performance.now(),
  warmMs = WARM_MS,
} = {}) {
  let stream = null;
  let opening = null; // Promise<MediaStream> selama mikrofon dibuka
  let idleTimer = null;
  let take = null; // rekaman yang sedang berjalan: { ready, recorder, chunks, startedAt }

  function closeMic() {
    stream?.getTracks().forEach((t) => t.stop());
    stream = null;
    opening = null;
  }

  function keepWarm() {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(closeMic, warmMs);
  }

  function openMic() {
    if (stream?.active !== false && stream) return Promise.resolve(stream);
    if (!opening) {
      opening = getMedia(CONSTRAINTS).then(
        (s) => (stream = s),
        (err) => {
          opening = null;
          throw micError(err);
        },
      );
    }
    return opening;
  }

  return {
    get recording() {
      return Boolean(take);
    },

    /** Mulai merekam. Memanggil lagi saat sedang merekam = rekaman yang sama. */
    start() {
      if (take) return take.ready;
      clearTimeout(idleTimer);
      const current = { recorder: null, chunks: [], startedAt: 0 };
      current.ready = openMic().then((s) => {
        if (take !== current) return; // dibatalkan sebelum mikrofon siap
        const rec = new Recorder(s, MIME ? { mimeType: MIME } : undefined);
        rec.ondataavailable = (e) => e.data.size && current.chunks.push(e.data);
        rec.start();
        current.recorder = rec;
        current.startedAt = now();
      });
      current.ready.catch(() => {
        if (take === current) take = null;
      });
      take = current;
      return current.ready;
    },

    /** Berhenti merekam → Blob audio, atau null kalau terlalu pendek / batal. */
    async stop() {
      const current = take;
      if (!current) return null;
      await current.ready.catch(() => {});
      take = null;
      keepWarm();
      const rec = current.recorder;
      if (!rec) return null;
      const done = new Promise((resolve) => (rec.onstop = resolve));
      rec.stop();
      await done;
      const long = now() - current.startedAt >= MIN_RECORDING_MS;
      const type = rec.mimeType || "audio/webm";
      return long && current.chunks.length ? new Blob(current.chunks, { type }) : null;
    },

    /** Buang rekaman ini (mikrofon tetap siap sebentar). */
    cancel() {
      const current = take;
      take = null;
      if (current?.recorder?.state === "recording") current.recorder.stop();
      keepWarm();
    },
  };
}

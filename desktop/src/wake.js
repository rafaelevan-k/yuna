/**
 * Wake word "Yuna": mikrofon terus mendengarkan (hanya kalau dinyalakan di Pengaturan).
 * Ucapan dipotong di sini (vad.js), lalu tiap potongan pendek diperiksa backend dengan Whisper
 * kecil yang jalan di komputer ini. Tidak ada suara yang dikirim ke internet.
 *
 *   mode "wake":    tunggu "Yuna" → onWake(command) ("" kalau hanya memanggil)
 *   mode "command": setelah dipanggil tanpa perintah, ucapan berikutnya direkam utuh
 */
import { detectWake } from "./api.js";
import { createSegmenter, encodeWav, SAMPLE_RATE } from "./vad.js";

const COMMAND_WAIT_MS = 7000; // menunggu perintah setelah dipanggil

export function createWakeWord({ onWake, paused = () => false, onError = console.warn }) {
  let stream = null;
  let ctx = null;
  let node = null;
  let checking = false; // satu potongan diperiksa backend pada satu waktu
  let command = null; // { resolve, timer } selama mode "command"

  const segmenter = createSegmenter({
    onStart() {
      if (command) clearTimeout(command.timer); // sudah mulai bicara: tunggu sampai selesai
    },
    onSegment(samples) {
      const wav = encodeWav(samples);
      if (command) return endCommand(wav);
      if (checking) return;
      checking = true;
      detectWake(wav)
        .then((r) => r.wake && !paused() && onWake(r.command.trim()))
        .catch(onError)
        .finally(() => (checking = false));
    },
  });

  function endCommand(blob) {
    const current = command;
    command = null;
    clearTimeout(current?.timer);
    current?.resolve(blob);
  }

  async function start() {
    if (stream) return;
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
    const source = ctx.createMediaStreamSource(stream);
    // ScriptProcessor: AudioWorklet butuh skrip terpisah, CSP jendela Yuna hanya mengizinkan 'self'
    node = ctx.createScriptProcessor(1024, 1, 1);
    const mute = ctx.createGain();
    mute.gain.value = 0;
    node.onaudioprocess = (e) => {
      // Yuna sedang bicara / sudah mendengarkan lewat Ctrl+Alt: jangan dengar diri sendiri
      if (!command && paused()) return segmenter.reset();
      segmenter.push(new Float32Array(e.inputBuffer.getChannelData(0)));
    };
    source.connect(node);
    node.connect(mute);
    mute.connect(ctx.destination);
  }

  function stop() {
    endCommand(null);
    node?.disconnect();
    ctx?.close().catch(() => {});
    stream?.getTracks().forEach((t) => t.stop());
    stream = ctx = node = null;
    segmenter.reset();
  }

  return {
    get on() {
      return Boolean(stream);
    },
    /** Nyalakan / matikan. Gagal membuka mikrofon → error dilempar. */
    async set(on) {
      if (on) await start();
      else stop();
    },
    /** Rekam ucapan berikutnya (perintah setelah dipanggil) → Blob WAV, atau null kalau diam saja. */
    captureCommand() {
      endCommand(null);
      segmenter.reset();
      return new Promise((resolve) => {
        command = { resolve, timer: setTimeout(() => endCommand(null), COMMAND_WAIT_MS) };
      });
    },
    cancelCommand() {
      endCommand(null);
    },
  };
}

/**
 * Deteksi ucapan sederhana (berbasis energi) untuk wake word: memotong suara mikrofon jadi
 * potongan ucapan. Hanya potongan ini yang dikirim ke backend untuk diperiksa ("Yuna?"),
 * bukan aliran suara terus-menerus. Murni (tanpa Web Audio), supaya mudah dites.
 */
export const SAMPLE_RATE = 16000;
const START_MS = 120; // suara di atas ambang selama ini = mulai bicara
const END_MS = 700; // hening selama ini = selesai bicara
const PRE_ROLL_MS = 300; // ikut disertakan sebelum ucapan terdeteksi (konsonan awal)
export const MIN_SPEECH_MS = 300;
export const MAX_SPEECH_MS = 6000;

const rms = (frame) => Math.sqrt(frame.reduce((sum, v) => sum + v * v, 0) / (frame.length || 1));

/**
 * push(frame) dengan Float32Array sampel mono SAMPLE_RATE. onSegment(Float32Array) dipanggil
 * untuk tiap ucapan yang selesai (MIN_SPEECH_MS sampai MAX_SPEECH_MS; yang lebih panjang
 * dipotong). onStart() dipanggil saat ucapan mulai terdengar.
 */
export function createSegmenter({ onSegment, onStart = () => {}, rate = SAMPLE_RATE } = {}) {
  let floor = 0.003; // perkiraan derau ruangan
  let speaking = false;
  let loudMs = 0;
  let quietMs = 0;
  let speech = [];
  let speechLen = 0;
  const preRoll = [];
  let preLen = 0;
  const ms = (n) => (n / rate) * 1000;

  function finish() {
    const total = speechLen;
    const out = new Float32Array(total);
    let at = 0;
    for (const f of speech) {
      out.set(f, at);
      at += f.length;
    }
    speaking = false;
    speech = [];
    speechLen = 0;
    loudMs = 0;
    quietMs = 0;
    if (ms(total) >= MIN_SPEECH_MS + PRE_ROLL_MS * 0.5) onSegment(out);
  }

  return {
    get speaking() {
      return speaking;
    },
    get floor() {
      return floor;
    },
    push(frame) {
      const level = rms(frame);
      const loud = level > Math.max(floor * 3, 0.012);
      const d = ms(frame.length);
      if (!speaking) {
        // Derau ruangan diikuti pelan-pelan (hanya saat tidak ada yang bicara)
        if (!loud) floor = floor * 0.97 + level * 0.03;
        preRoll.push(frame);
        preLen += frame.length;
        while (preRoll.length > 1 && ms(preLen - preRoll[0].length) >= PRE_ROLL_MS) preLen -= preRoll.shift().length;
        loudMs = loud ? loudMs + d : 0;
        if (loudMs >= START_MS) {
          speaking = true;
          quietMs = 0;
          speech = [...preRoll];
          speechLen = preLen;
          preRoll.length = 0;
          preLen = 0;
          onStart();
        }
        return;
      }
      speech.push(frame);
      speechLen += frame.length;
      quietMs = level > Math.max(floor * 2, 0.008) ? 0 : quietMs + d;
      if (quietMs >= END_MS || ms(speechLen) >= MAX_SPEECH_MS) finish();
    },
    /** Lupakan ucapan yang sedang berjalan (mis. Yuna sendiri mulai bicara). */
    reset() {
      speaking = false;
      speech = [];
      speechLen = 0;
      loudMs = 0;
      quietMs = 0;
    },
  };
}

/** Sampel float mono → file WAV 16-bit PCM. */
export function encodeWav(samples, rate = SAMPLE_RATE) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buffer);
  const text = (at, s) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  v.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // mono
  v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true);
  v.setUint16(34, 16, true);
  text(36, "data");
  v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

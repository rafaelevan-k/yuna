/**
 * Memutar suara Yuna (audio TTS dari backend) sambil menghitung bentuk mulut
 * (viseme aa/ih/ou/ee/oh) dari spektrum suara, untuk lip sync.
 */
export function createVoice() {
  let ctx = null;
  let analyser = null;
  let freq = null;
  let audio = null;
  let source = null;
  let playing = false; // benar-benar terdengar (bukan sedang memuat)
  const visemes = { aa: 0, ih: 0, ou: 0, ee: 0, oh: 0 };

  function ensureContext() {
    if (ctx) return;
    ctx = new AudioContext();
    analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    analyser.smoothingTimeConstant = 0.5;
    analyser.connect(ctx.destination);
    freq = new Float32Array(analyser.frequencyBinCount);
  }

  function band(lo, hi) {
    const hz = ctx.sampleRate / analyser.fftSize;
    let sum = 0;
    let n = 0;
    for (let i = Math.floor(lo / hz); i <= Math.ceil(hi / hz) && i < freq.length; i++) {
      sum += 10 ** (freq[i] / 20);
      n++;
    }
    return n ? sum / n : 0;
  }

  function stop() {
    playing = false;
    source?.disconnect();
    source = null;
    if (audio) {
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    }
    audio = null;
  }

  return {
    get speaking() {
      return playing;
    },

    /**
     * Posisi suara yang sedang diputar: { time, duration } dalam detik (duration 0 kalau
     * panjangnya belum diketahui), atau null kalau tidak ada suara.
     */
    get clock() {
      if (!audio) return null;
      const d = audio.duration;
      return { time: audio.currentTime, duration: Number.isFinite(d) && d > 0 ? d : 0 };
    },

    /** Putar audio dari URL; selesai (resolve) saat audio habis atau dihentikan. */
    async play(url) {
      stop();
      ensureContext();
      await ctx.resume();
      const el = new Audio();
      el.crossOrigin = "anonymous"; // supaya bisa dianalisis (backend mengizinkan origin ini)
      el.src = url;
      audio = el;
      source = ctx.createMediaElementSource(el);
      source.connect(analyser);
      el.addEventListener("playing", () => audio === el && (playing = true));
      el.addEventListener("waiting", () => audio === el && (playing = false));
      return new Promise((resolve, reject) => {
        el.addEventListener("ended", () => {
          if (audio === el) stop();
          resolve();
        });
        el.addEventListener("error", () => {
          if (audio === el) stop();
          reject(new Error("Suara gagal diputar."));
        });
        el.play().catch((err) => {
          if (audio === el) stop();
          reject(err);
        });
      });
    },

    stop,

    /** Bentuk mulut saat ini (0..1 per viseme). */
    visemes() {
      for (const k in visemes) visemes[k] = 0;
      if (!playing || !analyser) return visemes;
      analyser.getFloatFrequencyData(freq);
      const low = band(250, 750);
      const mid = band(750, 1600);
      const high = band(1600, 3500);
      const vol = Math.min(1, (low + mid + high) * 60);
      if (vol < 0.06) return visemes;
      const total = low + mid + high + 1e-9;
      const l = low / total;
      const m = mid / total;
      const h = high / total;
      if (h > 0.38) visemes[m > 0.3 ? "ee" : "ih"] = vol;
      else if (l > 0.6) visemes[m < 0.22 ? "ou" : "oh"] = vol;
      else visemes.aa = vol;
      return visemes;
    },
  };
}

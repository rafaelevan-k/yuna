/**
 * Memutar suara Yuna (audio TTS dari backend) sambil menghitung bentuk mulut
 * (viseme aa/ih/ou/ee/oh) dari spektrum suara, untuk lip sync.
 */
/**
 * Perkiraan durasi total (detik) dari potongan yang sudah diketahui panjangnya; sisanya
 * diperkirakan dari panjang teksnya. 0 kalau belum ada yang diketahui.
 */
export function estimateDuration(durations, weights) {
  let known = 0;
  let knownWeight = 0;
  let restWeight = 0;
  durations.forEach((d, i) => {
    if (d > 0) {
      known += d;
      knownWeight += weights[i];
    } else restWeight += weights[i];
  });
  if (!knownWeight) return 0;
  return known + (restWeight * known) / knownWeight;
}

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

  /** Antrean potongan suara yang sedang diputar (satu jawaban bisa terdiri dari beberapa kalimat). */
  let queue = null;

  function stop() {
    playing = false;
    source?.disconnect();
    source = null;
    const q = queue;
    queue = null;
    audio = null;
    if (!q) return;
    for (const el of q.els) {
      if (!el) continue;
      el.pause();
      el.removeAttribute("src");
      el.load();
    }
    q.cancel?.();
  }

  /** Elemen audio untuk potongan ke-i (dimuat lebih dulu supaya tidak ada jeda antar kalimat). */
  function load(q, i) {
    if (i >= q.urls.length) return null;
    if (q.els[i]) return q.els[i];
    const el = new Audio();
    el.crossOrigin = "anonymous"; // supaya bisa dianalisis (backend mengizinkan origin ini)
    el.preload = "auto";
    el.addEventListener("loadedmetadata", () => {
      if (Number.isFinite(el.duration) && el.duration > 0) q.durations[i] = el.duration;
    });
    el.src = q.urls[i];
    q.els[i] = el;
    return el;
  }

  /** Putar satu potongan sampai habis. */
  function playOne(q, el) {
    audio = el;
    source?.disconnect();
    source = ctx.createMediaElementSource(el);
    source.connect(analyser);
    el.addEventListener("playing", () => audio === el && (playing = true));
    el.addEventListener("waiting", () => audio === el && (playing = false));
    return new Promise((resolve, reject) => {
      q.cancel = () => reject(new DOMException("Suara dihentikan.", "AbortError"));
      el.addEventListener("ended", () => {
        playing = false;
        resolve();
      });
      el.addEventListener("error", () => reject(new Error("Suara gagal diputar.")));
      el.play().catch(reject);
    });
  }

  return {
    get speaking() {
      return playing;
    },

    /**
     * Posisi suara: { time, duration } dalam detik sejak kalimat pertama, atau null kalau tidak
     * ada suara. duration = perkiraan panjang seluruh jawaban (0 kalau belum diketahui);
     * makin tepat setiap kali panjang potongan berikutnya diketahui.
     */
    get clock() {
      if (!queue) return null;
      const current = audio?.currentTime ?? 0;
      return { time: queue.elapsed + current, duration: estimateDuration(queue.durations, queue.weights) };
    },

    /**
     * Putar suara: satu URL, atau beberapa potongan (per kalimat) berurutan. weights = panjang
     * teks tiap potongan, untuk memperkirakan durasi total sebelum semua potongan siap.
     * Selesai (resolve) saat potongan terakhir habis; AbortError kalau dihentikan.
     */
    async play(urls, weights) {
      stop();
      ensureContext();
      await ctx.resume();
      const list = Array.isArray(urls) ? urls : [urls];
      const q = {
        urls: list,
        weights: weights?.length === list.length ? weights : list.map(() => 1),
        durations: list.map(() => 0),
        els: [],
        elapsed: 0,
        cancel: null,
      };
      queue = q;
      try {
        for (let i = 0; i < list.length; i++) {
          const el = load(q, i);
          load(q, i + 1);
          await playOne(q, el);
          q.elapsed += q.durations[i] || el.currentTime;
          audio = null;
        }
      } finally {
        if (queue === q) stop();
      }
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

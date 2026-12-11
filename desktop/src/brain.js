/**
 * Perilaku Yuna di desktop sebagai state machine murni (tanpa three.js / DOM),
 * supaya mudah dites. Satuan: piksel CSS; y = tinggi kaki dari lantai (0 = berdiri).
 *
 *   idle --(waktu habis)--> walk --(sampai)--> idle
 *   (state apa pun) --(dipegang)--> drag --(dilepas)--> fall --> land --> idle
 *   idle/walk --(dipanggil)--> walk cepat ke kursor --> idle
 *
 * Kegiatan saat idle (dinyalakan lewat setActivities):
 *   idle --> walk ke bawah jendela aktif --> jump --> sit di tepi atasnya --(bosan)--> fall --> idle
 *   idle --> sit di lantai --(bosan)--> idle
 *   ngantuk (malam / PC lama tidak dipakai) --> sit + sleeping --(bangun)--> idle
 *   musik diputar --> diam di tempat dan bergoyang (flag music; pose diatur avatar)
 * Jendela tempat duduk = { id, left, right, top } dalam koordinat jendela Yuna.
 */
export const WALK_SPEED = 75; // px/detik
export const GRAVITY = 2600; // px/detik²
export const LAND_TIME = 0.45; // detik jongkok kecil setelah mendarat
export const HURRY = 3.5; // kelipatan kecepatan saat dipanggil (shortcut)
export const MIN_SPEED = 0.25;
export const MAX_SPEED = 3;
export const JUMP_CLEARANCE = 50; // px: loncatan sedikit lebih tinggi dari tepi jendela
export const MIN_LEDGE_WIDTH = 220; // jendela yang lebih sempit tidak didudukinya
export const SLEEP_IDLE_SECS = 300; // PC tidak disentuh 5 menit → tertidur
export const NIGHT_QUIET_SECS = 180; // malam hari: tertidur kalau 3 menit tidak diajak main

/**
 * Apakah Yuna mengantuk. Siang: kalau keyboard & mouse lama tidak disentuh. Malam (23.00 sampai
 * 05.00): juga saat kamu masih bekerja, kalau sudah beberapa menit tidak berinteraksi dengannya.
 * Musik membuatnya tetap terjaga.
 */
export function isSleepy({ hour, idleSecs = 0, quietSecs = 0, music = false }) {
  if (music) return false;
  if (idleSecs >= SLEEP_IDLE_SECS) return true;
  return (hour >= 23 || hour < 5) && quietSecs >= NIGHT_QUIET_SECS;
}

export function createBrain({ width, margin = 120, random = Math.random } = {}) {
  const b = {
    state: "idle",
    x: width / 2,
    y: 0,
    vy: 0,
    facing: 0, // -1 kiri, 0 menghadap layar, 1 kanan
    targetX: null,
    timer: 2 + random() * 2,
    width,
    busy: false, // gelembung chat terbuka → tidak jalan-jalan
    roam: true, // false = diam di tempat (diatur dari Pengaturan)
    grounded: false, // true = setengah badan: hanya bisa digeser ke samping, tidak diangkat
    pace: 1, // 1 = jalan santai, HURRY = bergegas karena dipanggil
    speed: 1, // pengali kecepatan jalan (diatur dari Pengaturan)
    grab: { dx: 0, dy: 0 },
    height: 0, // tinggi jendela Yuna (lantai = tepi bawahnya)
    seat: 0, // px dari kaki ke pantat: Yuna duduk di jendela setinggi ini di bawah tepinya
    body: 0, // tinggi badan Yuna (px), supaya kepalanya tidak keluar layar saat duduk di atas
    allow: { perch: false, sit: false, sleep: false, dance: false },
    ledge: null, // jendela aktif yang bisa diduduki
    perch: null, // jendela yang sedang diduduki
    plan: null, // "perch" = sedang berjalan ke bawah jendela untuk meloncat ke atasnya
    sleepy: false,
    sleeping: false,
    music: false,
    afterLand: null, // dipanggil saat sedang duduk di jendela: turun dulu, lalu ke x ini
    dropped: false, // jatuh karena dilepas dari drag (boleh tersangkut di tepi jendela)
  };

  function pickTarget() {
    const lo = margin;
    const hi = Math.max(lo + 1, b.width - margin);
    let x = lo + random() * (hi - lo);
    // Jangan cuma geser sedikit: minimal 160px dari posisi sekarang kalau layarnya cukup lebar
    if (Math.abs(x - b.x) < 160 && hi - lo > 400) x = b.x + (x >= b.x ? 160 : -160);
    return Math.min(Math.max(x, lo), hi);
  }

  function toIdle(min = 3, max = 9) {
    b.state = "idle";
    b.pace = 1;
    b.targetX = null;
    b.facing = 0;
    b.plan = null;
    b.timer = min + random() * (max - min);
  }

  /** Tinggi kaki saat duduk di jendela ini (null = tidak bisa diduduki). */
  function perchY(ledge) {
    if (!ledge || ledge.right - ledge.left < MIN_LEDGE_WIDTH) return null;
    const y = b.height - ledge.top - b.seat;
    if (y < 60 || ledge.top < b.body - b.seat + 10) return null; // terlalu rendah / kepala keluar layar
    return y;
  }
  const over = (ledge, x, pad = 40) => x >= ledge.left + pad && x <= ledge.right - pad;

  function sit(seconds, sleeping = false) {
    b.state = "sit";
    b.facing = 0;
    b.plan = null;
    b.sleeping = sleeping;
    b.timer = seconds;
  }

  /** Turun dari jendela dengan loncatan kecil. */
  function hopDown() {
    b.perch = null;
    b.sleeping = false;
    b.state = "fall";
    b.vy = -320;
  }

  /** Bangun / berdiri. Saat duduk di jendela: turun dulu. */
  function standUp() {
    if (b.perch) hopDown();
    else if (b.state === "sit") toIdle(2, 4);
    b.sleeping = false;
  }

  /** Waktu idle habis: pilih kegiatan berikutnya. */
  function nextActivity() {
    if (b.busy) return (b.timer = 2);
    if (b.allow.sleep && b.sleepy && !b.grounded) return sit(Infinity, true);
    if (b.allow.dance && b.music) return (b.timer = 2); // tetap di tempat sambil bergoyang
    const r = random();
    if (b.roam && b.allow.perch && r < 0.35 && perchY(b.ledge) !== null) {
      const { left, right } = b.ledge;
      b.targetX = Math.min(Math.max(left + 80 + random() * (right - left - 160), 40), b.width - 40);
      b.facing = b.targetX > b.x ? 1 : -1;
      b.state = "walk";
      b.plan = "perch";
      return;
    }
    if (b.allow.sit && !b.grounded && r >= 0.35 && r < 0.5) return sit(15 + random() * 25);
    if (!b.roam) return (b.timer = 2);
    b.targetX = pickTarget();
    b.facing = b.targetX > b.x ? 1 : -1;
    b.state = "walk";
  }

  /** Sampai di bawah jendela: loncat ke tepi atasnya. */
  function jumpUp() {
    const y = perchY(b.ledge);
    if (y === null || !over(b.ledge, b.x) || y <= b.y) return toIdle(2, 4);
    b.perch = { ...b.ledge };
    b.state = "jump";
    b.facing = 0;
    b.plan = null;
    b.vy = -Math.sqrt(2 * GRAVITY * (y - b.y + JUMP_CLEARANCE));
  }

  return Object.assign(b, {
    setWidth(w) {
      if (b.width <= 0) b.x = w / 2; // jendela belum punya ukuran saat dibuat
      b.width = w;
      b.x = Math.min(Math.max(b.x, 40), Math.max(40, w - 40));
    },

    setHeight(h) {
      b.height = h;
    },

    /** Ukuran badan Yuna (px): seat = kaki ke pantat, body = tinggi badan. */
    setBody(seat, body) {
      b.seat = seat;
      b.body = body;
    },

    /** Kegiatan saat idle yang boleh dilakukan: { perch, sit, sleep, dance }. */
    setActivities(allow) {
      b.allow = { ...b.allow, ...allow };
      if (!b.allow.perch && b.perch) hopDown();
      if (!b.allow.sleep && b.sleeping) standUp();
    },

    /**
     * Kabar dari sekitar: ledge = jendela aktif, perchRect = jendela yang sedang diduduki
     * (null = sudah ditutup/diminimalkan), sleepy, music.
     */
    sense({ ledge = null, perchRect, sleepy = false, music = false } = {}) {
      b.ledge = ledge;
      b.music = music;
      b.sleepy = sleepy;
      if (b.sleeping && !sleepy) standUp();
      // Ngantuk saat sedang duduk: tertidur di tempat (juga di atas jendela)
      if (sleepy && b.allow.sleep && b.state === "sit" && !b.sleeping) sit(Infinity, true);
      if (!b.perch || perchRect === undefined) return;
      if (!perchRect || perchY(perchRect) === null) {
        if (b.state === "sit") hopDown();
        else b.perch = null; // sedang meloncat: jatuh saja
        return;
      }
      // Jendelanya digeser: ikut bergeser (kalau jendelanya pindah jauh ke samping, jatuh)
      const dx = perchRect.left - b.perch.left;
      b.perch = { ...perchRect };
      if (b.state === "sit") {
        b.x += dx;
        b.y = perchY(perchRect);
        if (!over(perchRect, b.x, 10)) hopDown();
      }
    },

    /** Diajak berinteraksi (diklik, chat dibuka): bangun kalau sedang tidur. */
    wake() {
      if (b.sleeping) standUp();
    },

    /** Mulai dipegang kursor di (px, py) layar; groundY = posisi lantai di layar. */
    grabAt(px, py, groundY) {
      b.perch = null;
      b.sleeping = false;
      b.plan = null;
      b.state = "drag";
      b.grab = { dx: b.x - px, dy: groundY - b.y - py };
      b.facing = 0;
    },
    dragTo(px, py, groundY) {
      if (b.state !== "drag") return;
      b.x = Math.min(Math.max(px + b.grab.dx, 40), b.width - 40);
      b.y = b.grounded ? 0 : Math.max(0, groundY - (py + b.grab.dy));
    },
    release() {
      if (b.state !== "drag") return;
      b.vy = 0;
      b.dropped = true;
      if (b.grounded) return toIdle(2, 5);
      if (b.y > 0) b.state = "fall";
      else {
        b.state = "land";
        b.timer = LAND_TIME;
      }
    },

    /** Jalan-jalan sendiri atau diam di tempat. Diam = tidak berjalan sama sekali, juga saat dipanggil. */
    setRoam(roam) {
      b.roam = roam;
      if (!roam && b.state === "walk") toIdle();
    },

    /** Setengah badan: tetap menempel di tepi bawah layar. */
    setGrounded(grounded) {
      b.grounded = grounded;
      if (grounded && b.y > 0) {
        b.y = 0;
        if (b.state === "fall" || b.state === "land") toIdle(2, 5);
      }
    },

    /** Kecepatan jalan: 1 = normal, dibatasi MIN_SPEED..MAX_SPEED. */
    setSpeed(speed) {
      b.speed = Number.isFinite(speed) ? Math.min(Math.max(speed, MIN_SPEED), MAX_SPEED) : 1;
    },

    setBusy(busy) {
      b.busy = busy;
      if (busy && b.sleeping) standUp();
      if (busy && b.state === "walk" && b.pace === 1) toIdle(); // bergegas ke kursor tetap diteruskan
    },

    /**
     * Dipanggil lewat shortcut: bergegas ke posisi x (biasanya kursor). Tidak saat dipegang/jatuh,
     * dan tidak saat diam di tempat (jalan-jalan dimatikan atau setengah badan).
     */
    comeTo(x) {
      if (b.roam && b.perch && b.state === "sit") {
        hopDown();
        b.afterLand = x;
        return true;
      }
      if (b.state === "sit" && !b.perch) toIdle();
      b.sleeping = false;
      if (!b.roam || (b.state !== "idle" && b.state !== "walk")) return false;
      const target = Math.min(Math.max(x, 40), Math.max(40, b.width - 40));
      if (Math.abs(target - b.x) < 30) return false;
      b.targetX = target;
      b.facing = target > b.x ? 1 : -1;
      b.state = "walk";
      b.pace = HURRY;
      return true;
    },

    update(dt) {
      switch (b.state) {
        case "idle":
          b.timer -= dt;
          if (b.timer <= 0) nextActivity();
          break;
        case "walk": {
          const step = WALK_SPEED * b.speed * b.pace * dt;
          const left = b.targetX - b.x;
          if (Math.abs(left) <= step) {
            b.x = b.targetX;
            if (b.plan === "perch") jumpUp();
            else toIdle();
          } else b.x += Math.sign(left) * step;
          break;
        }
        case "jump": {
          // Ke atas jendela: lintasan parabola, mendarat duduk di tepinya
          const target = b.perch && perchY(b.perch);
          b.vy += GRAVITY * dt;
          b.y -= b.vy * dt;
          if (!target) {
            b.perch = null;
            b.state = "fall";
          } else if (b.vy > 0 && b.y <= target) {
            b.y = target;
            sit(20 + random() * 40);
          }
          break;
        }
        case "sit":
          if (b.sleeping) break; // tidur sampai dibangunkan (lihat sense / wake)
          b.timer -= dt;
          if (b.timer <= 0 && !(b.music && b.allow.dance)) {
            if (b.perch) hopDown();
            else toIdle(2, 5);
          }
          break;
        case "fall": {
          const before = b.y;
          b.vy += GRAVITY * dt;
          b.y -= b.vy * dt;
          // Jatuh melewati tepi jendela aktif (mis. dilepas di atasnya): duduk di sana
          const ledgeY = b.dropped && b.allow.perch && !b.grounded ? perchY(b.ledge) : null;
          if (ledgeY !== null && b.vy > 0 && before >= ledgeY && b.y < ledgeY && over(b.ledge, b.x)) {
            b.perch = { ...b.ledge };
            b.y = ledgeY;
            b.dropped = false;
            sit(20 + random() * 40);
          } else if (b.y <= 0) {
            b.dropped = false;
            b.y = 0;
            b.state = "land";
            b.timer = LAND_TIME;
          }
          break;
        }
        case "land":
          b.timer -= dt;
          if (b.timer <= 0) {
            toIdle(2, 5);
            if (b.afterLand !== null) b.comeTo(b.afterLand);
            b.afterLand = null;
          }
          break;
      }
      return b;
    },
  });
}

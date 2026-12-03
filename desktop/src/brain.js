/**
 * Perilaku Yuna di desktop sebagai state machine murni (tanpa three.js / DOM),
 * supaya mudah dites. Satuan: piksel CSS; y = tinggi kaki dari lantai (0 = berdiri).
 *
 *   idle --(waktu habis)--> walk --(sampai)--> idle
 *   (state apa pun) --(dipegang)--> drag --(dilepas)--> fall --> land --> idle
 *   idle/walk --(dipanggil)--> walk cepat ke kursor --> idle
 */
export const WALK_SPEED = 75; // px/detik
export const GRAVITY = 2600; // px/detik²
export const LAND_TIME = 0.45; // detik jongkok kecil setelah mendarat
export const HURRY = 3.5; // kelipatan kecepatan saat dipanggil (shortcut)
export const MIN_SPEED = 0.25;
export const MAX_SPEED = 3;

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
    b.timer = min + random() * (max - min);
  }

  return Object.assign(b, {
    setWidth(w) {
      if (b.width <= 0) b.x = w / 2; // jendela belum punya ukuran saat dibuat
      b.width = w;
      b.x = Math.min(Math.max(b.x, 40), Math.max(40, w - 40));
    },

    /** Mulai dipegang kursor di (px, py) layar; groundY = posisi lantai di layar. */
    grabAt(px, py, groundY) {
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
      if (busy && b.state === "walk" && b.pace === 1) toIdle(); // bergegas ke kursor tetap diteruskan
    },

    /**
     * Dipanggil lewat shortcut: bergegas ke posisi x (biasanya kursor). Tidak saat dipegang/jatuh,
     * dan tidak saat diam di tempat (jalan-jalan dimatikan atau setengah badan).
     */
    comeTo(x) {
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
          if (b.timer <= 0 && (b.busy || !b.roam)) b.timer = 2;
          else if (b.timer <= 0) {
            b.targetX = pickTarget();
            b.facing = b.targetX > b.x ? 1 : -1;
            b.state = "walk";
          }
          break;
        case "walk": {
          const step = WALK_SPEED * b.speed * b.pace * dt;
          const left = b.targetX - b.x;
          if (Math.abs(left) <= step) {
            b.x = b.targetX;
            toIdle();
          } else b.x += Math.sign(left) * step;
          break;
        }
        case "fall":
          b.vy += GRAVITY * dt;
          b.y -= b.vy * dt;
          if (b.y <= 0) {
            b.y = 0;
            b.state = "land";
            b.timer = LAND_TIME;
          }
          break;
        case "land":
          b.timer -= dt;
          if (b.timer <= 0) toIdle(2, 5);
          break;
      }
      return b;
    },
  });
}

/**
 * Perilaku Yuna di desktop sebagai state machine murni (tanpa three.js / DOM),
 * supaya mudah dites. Satuan: piksel CSS; y = tinggi kaki dari lantai (0 = berdiri).
 *
 *   idle --(waktu habis)--> walk --(sampai)--> idle
 *   (state apa pun) --(dipegang)--> drag --(dilepas)--> fall --> land --> idle
 */
export const WALK_SPEED = 75; // px/detik
export const GRAVITY = 2600; // px/detik²
export const LAND_TIME = 0.45; // detik jongkok kecil setelah mendarat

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
      b.y = Math.max(0, groundY - (py + b.grab.dy));
    },
    release() {
      if (b.state !== "drag") return;
      b.vy = 0;
      if (b.y > 0) b.state = "fall";
      else {
        b.state = "land";
        b.timer = LAND_TIME;
      }
    },

    setBusy(busy) {
      b.busy = busy;
      if (busy && b.state === "walk") toIdle();
    },

    update(dt) {
      switch (b.state) {
        case "idle":
          b.timer -= dt;
          if (b.timer <= 0 && !b.busy) {
            b.targetX = pickTarget();
            b.facing = b.targetX > b.x ? 1 : -1;
            b.state = "walk";
          }
          break;
        case "walk": {
          const step = WALK_SPEED * dt;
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

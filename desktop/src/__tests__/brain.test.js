import { describe, expect, it } from "vitest";
import { createBrain, HURRY, isSleepy, LAND_TIME, MAX_SPEED, WALK_SPEED } from "../brain.js";

const run = (brain, seconds, dt = 1 / 60) => {
  for (let t = 0; t < seconds; t += dt) brain.update(dt);
};

describe("brain", () => {
  it("idles, then walks to a target facing the walking direction", () => {
    const b = createBrain({ width: 1600, random: () => 0.9 });
    expect(b.state).toBe("idle");
    run(b, 5);
    expect(b.state).toBe("walk");
    expect(b.facing).toBe(1);
    const before = b.x;
    b.update(0.5);
    expect(b.x - before).toBeCloseTo(WALK_SPEED / 2, 0);
  });

  it("walks at the speed set in Settings, within limits", () => {
    const b = createBrain({ width: 1600, random: () => 0.9 });
    b.setSpeed(2);
    run(b, 5);
    expect(b.state).toBe("walk");
    const before = b.x;
    b.update(0.5);
    expect(b.x - before).toBeCloseTo(WALK_SPEED, 0);
    b.setSpeed(99);
    expect(b.speed).toBe(MAX_SPEED);
    b.setSpeed(NaN);
    expect(b.speed).toBe(1);
  });

  it("stays put while busy (chat open)", () => {
    const b = createBrain({ width: 1600 });
    b.setBusy(true);
    run(b, 20);
    expect(b.state).toBe("idle");
    expect(b.x).toBe(800);
  });

  it("is dragged with the cursor, falls when released and lands", () => {
    const b = createBrain({ width: 1600 });
    const ground = 900;
    b.grabAt(800, 700, ground); // dipegang 200px di atas kaki
    b.dragTo(500, 400, ground); // kursor naik 300px dan ke kiri
    expect(b.state).toBe("drag");
    expect(b.x).toBe(500);
    expect(b.y).toBe(300);

    b.release();
    expect(b.state).toBe("fall");
    run(b, 1);
    expect(b.y).toBe(0);
    expect(b.state).toBe("idle");
  });

  it("lands immediately when dropped on the floor", () => {
    const b = createBrain({ width: 1600 });
    b.grabAt(800, 700, 900);
    b.release();
    expect(b.state).toBe("land");
    run(b, LAND_TIME + 0.1);
    expect(b.state).toBe("idle");
  });

  it("never leaves the screen", () => {
    const b = createBrain({ width: 1000 });
    b.grabAt(500, 800, 900);
    b.dragTo(-500, 800, 900);
    expect(b.x).toBe(40);
    b.dragTo(5000, 800, 900);
    expect(b.x).toBe(960);
  });

  it("hurries to the cursor when summoned, even with the chat open", () => {
    const b = createBrain({ width: 1600 });
    expect(b.comeTo(200)).toBe(true);
    b.setBusy(true); // chat terbuka saat dipanggil
    expect(b.state).toBe("walk");
    expect(b.facing).toBe(-1);
    const before = b.x;
    b.update(0.1);
    expect(before - b.x).toBeCloseTo(WALK_SPEED * HURRY * 0.1, 5);
    run(b, 3);
    expect(b.x).toBe(200);
    expect(b.state).toBe("idle");
    expect(b.pace).toBe(1);
    run(b, 20);
    expect(b.x).toBe(200); // lalu diam selama chat terbuka
  });

  it("ignores a summon while dragged or already next to the cursor", () => {
    const b = createBrain({ width: 1600 });
    expect(b.comeTo(810)).toBe(false);
    b.grabAt(800, 700, 900);
    expect(b.comeTo(100)).toBe(false);
    expect(b.state).toBe("drag");
  });

  it("stays in place when wandering is off, even when summoned", () => {
    const b = createBrain({ width: 1600, random: () => 0.9 });
    b.setRoam(false);
    run(b, 30);
    expect(b.state).toBe("idle");
    expect(b.x).toBe(800);
    expect(b.comeTo(300)).toBe(false);
    run(b, 5);
    expect(b.x).toBe(800);
    b.setRoam(true);
    run(b, 12);
    expect(b.x).not.toBe(800); // jalan-jalan lagi
  });

  it("stops hurrying to the cursor when wandering is turned off", () => {
    const b = createBrain({ width: 1600 });
    b.comeTo(200);
    b.update(0.1);
    b.setRoam(false);
    expect(b.state).toBe("idle");
  });

  it("only slides sideways when grounded (half body)", () => {
    const b = createBrain({ width: 1600 });
    b.setGrounded(true);
    b.grabAt(800, 700, 900);
    b.dragTo(500, 300, 900);
    expect(b.x).toBe(500);
    expect(b.y).toBe(0);
    b.release();
    expect(b.state).toBe("idle");
  });
});

/** Layar 1600x900, Yuna setinggi 400px (pantat 180px dari kaki), jendela aktif di x 500..1100, atas di y 400. */
function perchBrain(random = () => 0.1) {
  const b = createBrain({ width: 1600, random });
  b.setHeight(900);
  b.setBody(180, 400);
  b.setActivities({ perch: true, sit: true, sleep: true, dance: true });
  return b;
}
const WINDOW = { id: 7, left: 500, right: 1100, top: 450 };
const SEAT_Y = 900 - 450 - 180;

describe("idle activities", () => {
  it("walks under the active window, jumps up and sits on its top edge", () => {
    const b = perchBrain();
    b.sense({ ledge: WINDOW });
    run(b, 3);
    expect(b.state).toBe("walk");
    expect(b.plan).toBe("perch");
    run(b, 7);
    expect(b.state).toBe("sit");
    expect(b.perch.id).toBe(7);
    expect(b.y).toBeCloseTo(SEAT_Y, 5);
    expect(b.x).toBeGreaterThan(540);
    expect(b.x).toBeLessThan(1060);
  });

  it("moves along when the window is dragged and hops down when it is closed", () => {
    const b = perchBrain();
    b.sense({ ledge: WINDOW });
    run(b, 10);
    const x = b.x;
    b.sense({ ledge: null, perchRect: { ...WINDOW, left: 600, right: 1200, top: 350 } });
    expect(b.x).toBe(x + 100);
    expect(b.y).toBeCloseTo(900 - 350 - 180, 5);
    b.sense({ ledge: null, perchRect: null });
    expect(b.state).toBe("fall");
    run(b, 3);
    expect(b.y).toBe(0);
  });

  it("does not sit on windows that are too narrow or too high for her head", () => {
    const b = perchBrain();
    b.sense({ ledge: { ...WINDOW, right: 600 } });
    run(b, 5);
    expect(b.plan).toBeNull();
    const c = perchBrain();
    c.sense({ ledge: { ...WINDOW, top: 100 } });
    run(c, 5);
    expect(c.plan).toBeNull();
  });

  it("sits down on a window when dropped above it", () => {
    const b = perchBrain(() => 0.9);
    b.sense({ ledge: WINDOW });
    b.grabAt(800, 850, 900);
    b.dragTo(800, 300, 900);
    b.release();
    run(b, 2);
    expect(b.state).toBe("sit");
    expect(b.y).toBeCloseTo(SEAT_Y, 5);
  });

  it("falls asleep when sleepy and wakes up when touched", () => {
    const b = perchBrain(() => 0.9);
    b.sense({ sleepy: true });
    run(b, 10);
    expect(b.state).toBe("sit");
    expect(b.sleeping).toBe(true);
    run(b, 600);
    expect(b.sleeping).toBe(true);
    b.wake();
    b.sense({ sleepy: false });
    expect(b.sleeping).toBe(false);
    run(b, 5);
    expect(b.state).not.toBe("sit");
  });

  it("falls asleep right where she sits, even on a window", () => {
    const b = perchBrain();
    b.sense({ ledge: WINDOW });
    run(b, 10);
    b.sense({ ledge: WINDOW, perchRect: WINDOW, sleepy: true });
    expect(b.sleeping).toBe(true);
    run(b, 600);
    expect(b.state).toBe("sit");
    expect(b.perch.id).toBe(7);
  });

  it("stays in place while music plays", () => {
    const b = perchBrain(() => 0.9);
    b.sense({ music: true });
    run(b, 60);
    expect(b.state).toBe("idle");
    expect(b.x).toBe(800);
  });

  it("climbs down first when summoned while sitting on a window", () => {
    const b = perchBrain();
    b.sense({ ledge: WINDOW });
    run(b, 10);
    expect(b.state).toBe("sit");
    expect(b.comeTo(100)).toBe(true);
    run(b, 3);
    expect(b.state).toBe("walk");
    expect(b.targetX).toBe(100);
  });

  it("does nothing extra while the activities are off", () => {
    const b = createBrain({ width: 1600, random: () => 0.1 });
    b.setHeight(900);
    b.setBody(180, 400);
    b.sense({ ledge: WINDOW, sleepy: true, music: true });
    run(b, 5);
    expect(b.state).toBe("walk");
    expect(b.plan).toBeNull();
  });
});

describe("isSleepy", () => {
  it.each([
    [{ hour: 14, idleSecs: 400 }, true],
    [{ hour: 14, idleSecs: 10, quietSecs: 9999 }, false],
    [{ hour: 23, idleSecs: 0, quietSecs: 200 }, true],
    [{ hour: 2, idleSecs: 0, quietSecs: 60 }, false],
    [{ hour: 2, idleSecs: 900, music: true }, false],
  ])("%o -> %s", (state, sleepy) => expect(isSleepy(state)).toBe(sleepy));
});

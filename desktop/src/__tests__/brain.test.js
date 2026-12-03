import { describe, expect, it } from "vitest";
import { createBrain, HURRY, LAND_TIME, MAX_SPEED, WALK_SPEED } from "../brain.js";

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

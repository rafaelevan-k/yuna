import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createSubtitle } from "../subtitle.js";

function fakeElement() {
  const children = {};
  return {
    hidden: true,
    textContent: "",
    classList: { add() {}, remove() {}, toggle() {} },
    set innerHTML(_) {},
    querySelector: (sel) => (children[sel] ||= fakeElement()),
  };
}

describe("subtitle", () => {
  let now = 0;
  beforeEach(() => {
    vi.stubGlobal("document", { getElementById: () => fakeElement() });
    vi.stubGlobal("performance", { now: () => now });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("types without voice when the voice never arrives (no endless recursion)", () => {
    const voice = { progress: null };
    const sub = createSubtitle({ voice });
    now = 0;
    sub.say("Halo Revs, ini jawaban yang lumayan panjang.", { speech: true });
    now = 25_000; // lewat batas tunggu suara
    expect(() => sub.update(now)).not.toThrow();
    now = 25_500;
    expect(() => sub.update(now)).not.toThrow();
    expect(sub.visible).toBe(true);
  });

  it("falls back to typing when the voice fails after the wait", () => {
    const voice = { progress: null };
    const sub = createSubtitle({ voice });
    now = 0;
    sub.say("Halo Revs.", { speech: true });
    now = 25_000;
    expect(() => sub.speechEnded(false)).not.toThrow();
  });
});

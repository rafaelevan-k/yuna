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
    const voice = { clock: null };
    const sub = createSubtitle({ voice });
    now = 0;
    sub.say("Halo Revs, ini jawaban yang lumayan panjang.", { speech: true });
    now = 25_000; // lewat batas tunggu suara
    expect(() => sub.update(now)).not.toThrow();
    now = 25_500;
    expect(() => sub.update(now)).not.toThrow();
    expect(sub.visible).toBe(true);
  });

  it("follows the voice and keeps the last line after the voice ends", () => {
    const voice = { clock: null };
    const sub = createSubtitle({ voice });
    const line = () => sub.el.querySelector(".line").textContent;
    now = 0;
    const first = "Satu dua tiga empat lima enam tujuh delapan sembilan sepuluh.";
    sub.say(`${first} Sebelas dua belas tiga belas empat belas lima belas enam belas.`, { speech: true });
    voice.clock = { time: 0, duration: 0 }; // suara sedang dimuat
    sub.update(now);
    expect(line()).toBe("");
    voice.clock = { time: 3, duration: 4 };
    sub.update(now);
    expect(line()).toBe(first); // baris pertama sudah utuh dan masih tampil untuk dibaca
    voice.clock = null; // suara selesai
    sub.speechEnded(true);
    now = 2000; // detik ke-5 jadwal: suara sudah habis, baris kedua masih diketik
    sub.update(now);
    expect(sub.visible).toBe(true);
    expect(line().startsWith("Sebelas")).toBe(true);
  });

  it("falls back to typing when the voice fails after the wait", () => {
    const voice = { clock: null };
    const sub = createSubtitle({ voice });
    now = 0;
    sub.say("Halo Revs.", { speech: true });
    now = 25_000;
    expect(() => sub.speechEnded(false)).not.toThrow();
  });
});

describe("estimateDuration", () => {
  it("estimates the rest of the voice from the sentences already loaded", async () => {
    const { estimateDuration } = await import("../voice.js");
    expect(estimateDuration([0, 0], [10, 30])).toBe(0);
    expect(estimateDuration([2, 0], [10, 30])).toBe(8); // 2 detik untuk 10 huruf → 30 huruf ±6 detik
    expect(estimateDuration([2, 5], [10, 30])).toBe(7);
  });
});
